//! Poseidon2 over BabyBear: the permutation on 24 field elements (8 full rounds, 21 partial
//! rounds, S-box x^7), with the parameters in `poseidon2_constants`.

use crate::poseidon2_constants::{DIAGONAL, FIRST_FULL, LAST_FULL, PARTIAL};

pub const P: u64 = 15 * (1 << 27) + 1;
/// 2^32 mod p, and its inverse: elements cross the extrinsic boundary in Montgomery form.
const R: u64 = 268435454;
const R_INV: u64 = 943718400;

fn sbox(x: u64) -> u64 {
  let x2 = x * x % P;
  let x4 = x2 * x2 % P;
  x4 * x2 % P * x % P
}

/// The external matrix: a 4-by-4 block on each group of four cells, then each cell gains
/// the sum of the cells in its position across the groups.
fn external(cells: &mut [u64; 24]) {
  let mut sums = [0u64; 4];
  for group in cells.chunks_exact_mut(4) {
    let (t0, t1) = (group[0] + group[1], group[2] + group[3]);
    let (t2, t3) = (2 * group[1] + t1, 2 * group[3] + t0);
    let (t4, t5) = (4 * t1 + t3, 4 * t0 + t2);
    let block = [(t3 + t5) % P, t5 % P, (t2 + t4) % P, t4 % P];
    for j in 0..4 {
      sums[j] += block[j];
      group[j] = block[j];
    }
  }
  for (i, cell) in cells.iter_mut().enumerate() {
    *cell = (*cell + sums[i % 4]) % P;
  }
}

fn full_round(cells: &mut [u64; 24], constants: &[u32]) {
  for (cell, &constant) in cells.iter_mut().zip(constants) {
    *cell = sbox((*cell + constant as u64) % P);
  }
  external(cells);
}

/// The permutation, on plain values below p.
pub fn permute(cells: &mut [u64; 24]) {
  external(cells);
  for round in FIRST_FULL.chunks_exact(24) {
    full_round(cells, round);
  }
  for &constant in &PARTIAL {
    cells[0] = sbox((cells[0] + constant as u64) % P);
    let sum = cells.iter().sum::<u64>() % P;
    for (cell, &diagonal) in cells.iter_mut().zip(&DIAGONAL) {
      *cell = (sum + diagonal as u64 * *cell) % P;
    }
  }
  for round in LAST_FULL.chunks_exact(24) {
    full_round(cells, round);
  }
}

/// The permutation on elements in Montgomery form. A word that is not below p is reduced
/// first.
pub fn permute_montgomery(words: [u32; 24]) -> [u32; 24] {
  let mut cells = words.map(|w| w as u64 % P * R_INV % P);
  permute(&mut cells);
  cells.map(|x| (x * R % P) as u32)
}

#[cfg(test)]
mod tests {
  use super::*;

  #[test]
  fn montgomery_constants() {
    assert_eq!(R, (1u64 << 32) % P);
    assert_eq!(R * R_INV % P, 1);
  }

  /// The vector published with the parameters (risc0-zkp 3.0.6, `poseidon2_test_vectors`).
  #[test]
  fn published_vector() {
    let mut cells: [u64; 24] = core::array::from_fn(|i| i as u64);
    permute(&mut cells);
    let goal: [u64; 24] = [
      0x2ed3e23d, 0x12921fb0, 0x0e659e79, 0x61d81dc9, 0x32bae33b, 0x62486ae3, 0x1e681b60,
      0x24b91325, 0x2a2ef5b9, 0x50e8593e, 0x5bc818ec, 0x10691997, 0x35a14520, 0x2ba6a3c5,
      0x279d47ec, 0x55014e81, 0x5953a67f, 0x2f403111, 0x6b8828ff, 0x1801301f, 0x2749207a,
      0x3dc9cf21, 0x3c985ba2, 0x57a99864,
    ];
    assert_eq!(cells, goal);
  }

  #[test]
  fn montgomery_wrapper_agrees() {
    let words: [u32; 24] = core::array::from_fn(|i| (i as u64 * R % P) as u32);
    let mut cells: [u64; 24] = core::array::from_fn(|i| i as u64);
    permute(&mut cells);
    assert_eq!(permute_montgomery(words), cells.map(|x| (x * R % P) as u32));
  }
}
