//! Runs an Ivy program (`vine build` output) on the IVM, with zkvine's extrinsics added to
//! the standard ones.
//!
//!     zkvine-run PROGRAM.iv [--input FILE] [--breadth-first] [--workers N] [--heap BYTES]
//!                [--no-stats]

mod poseidon2;
mod poseidon2_constants;
mod sha256;

use std::{env, fs, io, process::exit, sync::Arc};

use ivm::{
  host::{
    Host, IVM,
    ext::{ExtFn, common, error},
    runner::Runner,
  },
  runtime::{Runtime, ext::ExtVal, heap::Heap, port::Port, wire::Wire},
};
use ivy::{name::Table, text::parser::Parser};
use vine_util::register::Register;

/// Reads `N32` values out of extrinsic inputs; `None` if any is of another type.
fn words<'ivm, const N: usize>(
  n32: ivm::runtime::ext::ExtTy<'ivm, u32>,
  inputs: [ExtVal<'ivm>; N],
) -> Option<[u32; N]> {
  let mut out = [0u32; N];
  for (word, input) in out.iter_mut().zip(inputs) {
    *word = n32.unwrap_static(input)?;
  }
  Some(out)
}

/// The extrinsics this runner adds. An input that is not an `N32` makes the call an error.
///
/// `zk:sha256:compress`: 24 inputs (the eight state words, then the sixteen block words)
/// and 8 outputs (the new state).
///
/// `zk:poseidon2:permute`: 24 inputs and 24 outputs, BabyBear elements in Montgomery form.
///
/// `zk:input:len`, `zk:input:byte`, `zk:input:word`: random access to the file given by
/// `--input` (empty without it). Each takes one `N32`: ignored by `len`; a byte offset for
/// the others. `byte` returns the byte there, `word` the 32-bit little-endian word starting
/// there; bytes past the end read as zero. They have no effect and need no `IO` value, so
/// any number of them can run at once.
fn extrinsics<'ivm>(input: Arc<Vec<u8>>) -> impl Register<Host<'ivm>> {
  let (for_len, for_byte, for_word) = (input.clone(), input.clone(), input);
  let byte_at = |data: &[u8], at: u64| data.get(at as usize).copied().unwrap_or(0) as u32;
  (
    ExtFn("zk:input:len", move |_: u32| for_len.len() as u32),
    ExtFn("zk:input:byte", move |at: u32| byte_at(&for_byte, at as u64)),
    ExtFn("zk:input:word", move |at: u32| {
      (0..4u64).fold(0u32, |word, i| word | byte_at(&for_word, at as u64 + i) << (8 * i))
    }),
    ExtFn("zk:sha256:compress", |host: &mut Host<'ivm>, _: &mut Table| {
      let n32 = host.register_ext_ty::<u32>();
      move |rt: &mut Runtime<'ivm, '_>, inputs: [ExtVal<'ivm>; 24], outputs: [Wire<'ivm>; 8]| {
        let Some(words) = words(n32, inputs) else { return error(rt, outputs) };
        let state: [u32; 8] = words[..8].try_into().unwrap();
        let block: [u32; 16] = words[8..].try_into().unwrap();
        for (wire, word) in outputs.into_iter().zip(sha256::compress(state, block)) {
          rt.link_wire(wire, Port::new_ext_val(n32.wrap_static(word)));
        }
      }
    }),
    ExtFn("zk:poseidon2:permute", |host: &mut Host<'ivm>, _: &mut Table| {
      let n32 = host.register_ext_ty::<u32>();
      move |rt: &mut Runtime<'ivm, '_>, inputs: [ExtVal<'ivm>; 24], outputs: [Wire<'ivm>; 24]| {
        let Some(words) = words(n32, inputs) else { return error(rt, outputs) };
        for (wire, word) in outputs.into_iter().zip(poseidon2::permute_montgomery(words)) {
          rt.link_wire(wire, Port::new_ext_val(n32.wrap_static(word)));
        }
      }
    }),
  )
}

fn usage() -> ! {
  eprintln!(
    "usage: zkvine-run PROGRAM.iv [--input FILE] [--breadth-first] [--workers N] [--heap BYTES] [--no-stats]"
  );
  exit(2)
}

fn main() {
  let mut path = None;
  let mut input_path: Option<String> = None;
  let (mut breadth_first, mut workers, mut heap_bytes, mut stats) = (false, 0usize, None, true);
  let mut args = env::args().skip(1);
  while let Some(arg) = args.next() {
    match arg.as_str() {
      "--breadth-first" | "-d" => breadth_first = true,
      "--no-stats" => stats = false,
      "--input" => input_path = Some(args.next().unwrap_or_else(|| usage())),
      "--workers" | "-w" => workers = args.next().and_then(|n| n.parse().ok()).unwrap_or_else(|| usage()),
      "--heap" | "-H" => heap_bytes = Some(args.next().and_then(|n| n.parse().ok()).unwrap_or_else(|| usage())),
      _ if arg.starts_with('-') || path.is_some() => usage(),
      _ => path = Some(arg),
    }
  }
  let Some(path) = path else { usage() };

  let source = fs::read_to_string(&path).unwrap_or_else(|err| {
    eprintln!("{path}: {err}");
    exit(2)
  });
  let input = Arc::new(match input_path {
    Some(input_path) => fs::read(&input_path).unwrap_or_else(|err| {
      eprintln!("{input_path}: {err}");
      exit(2)
    }),
    None => Vec::new(),
  });
  // Offsets are 32-bit: bytes beyond 4 GiB could not be read, so a program could not tell
  // that they were there. Refuse such a file.
  if input.len() > u32::MAX as usize {
    eprintln!("--input: the file is {} bytes; the limit is {}", input.len(), u32::MAX);
    exit(2)
  }
  let table = &mut Table::default();
  let nets = Parser::parse(table, &source)
    .and_then(|nets| nets.to_flat_nets())
    .unwrap_or_else(|err| {
      eprintln!("{path}: not a valid Ivy program: {err:?}");
      exit(2)
    });

  let program_args: Vec<String> = Vec::new();
  let mut heap = match heap_bytes {
    Some(bytes) => Heap::with_size(bytes).expect("heap allocation failed"),
    None => Heap::new(),
  };
  let mut ivm = IVM::new();
  let mut host = Host::new(&mut ivm);
  let all = (common::all(&program_args, io::stdin, io::stdout), extrinsics(input));
  let runner = Runner::new(&mut heap, &mut host, all, table, &nets);
  let (run_stats, flags) = runner.normalize(breadth_first, workers, ());

  if !flags.success() {
    eprintln!("\n{}", flags.error_message(false));
  }
  if stats {
    eprintln!("{run_stats}");
  }
  if !flags.success() {
    exit(1);
  }
}
