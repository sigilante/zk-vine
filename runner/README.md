# zkvine-run

Runs an Ivy program on the IVM with this repository's extrinsics added to the standard ones.
The stock `vine` command has a fixed set of extrinsics; this is the same runtime with more
registered.

## Build

The IVM is taken from a checkout of VineLang/vine at `runner/vine`, which is not tracked
here. Tested at commit `cf0c325`.

```sh
cd runner
git clone https://github.com/VineLang/vine vine && git -C vine checkout cf0c325   # or a symlink
cargo build -r
cargo test -r        # SHA-256 against the FIPS 180-4 examples; Poseidon2 against its published vector
```

## Use

Compile with the stock compiler, then run the Ivy it prints:

```sh
vine build bench/sha256_ext_bench.vi --lib zkvine > prog.iv
runner/target/release/zkvine-run prog.iv --breadth-first
```

Options: `--input FILE`, `--breadth-first` (`-d`), `--workers N` (`-w`), `--heap BYTES` (`-H`),
`--no-stats`. The input extrinsics read `FILE` without an `IO` value and in no order, so a
program can read different parts of it side by side; stdin stays a stream. Offsets and the
length are 32-bit, so the runner refuses an input file of 4 GiB or more (exit 2).
The program's own arguments are not passed through yet.

## Extrinsics added

| Name | In | Out | Meaning |
|---|---|---|---|
| `zk:sha256:compress` | 24 `N32`: the 8 state words, then the 16 block words | 8 `N32` | the SHA-256 compression function |
| `zk:poseidon2:permute` | 24 `N32`: BabyBear elements in Montgomery form | 24 `N32` | the Poseidon2 permutation (width 24) |
| `zk:input:len` | 1 `N32`, ignored | 1 `N32` | the length in bytes of the file given by `--input` (0 without it) |
| `zk:input:byte` | 1 `N32`: a byte offset | 1 `N32` | the byte there; 0 past the end |
| `zk:input:word` | 1 `N32`: a byte offset | 1 `N32` | the little-endian 32-bit word there; bytes past the end are 0 |

From Vine it is called through inline Ivy (`zkvine/sha256_ext.vi`):
`vi:ext#24[zk:sha256:compress](... ^0 ... ^7)`. An input that is not an `N32` makes the call
an error. A program that uses it and is run by the stock `vine run` stops at load with
"unknown extrinsic split fn".
