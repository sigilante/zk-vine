# ledger

An executable model of the ledger AIR in `docs/net-proofs.md`, for the symmetric interaction
combinators: `model.py` writes the trace of a reduction and checks it as a verifier would
(row constraints over BabyBear, LogUp sums over its degree-4 extension, the range check that
orders the rows); `test_model.py` runs honest traces of random nets, compares them with
`inets`, and checks that forged traces are rejected.

    python3 ledger/test_model.py     # about a minute; needs `inets` for the comparison

It models what a STARK would prove, without the STARK: nothing is committed and no FRI runs.
