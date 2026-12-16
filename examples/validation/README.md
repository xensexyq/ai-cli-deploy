# Offline answer checks

Use trusted, locally prepared inputs. From the repository root run the following offline smoke test.

```sh
python3 ai_task.py validate --contract examples/validation/filter.json < examples/validation/filter-answer.json
```

The command prints `checked` or `invalid` with error codes and zero-based mismatch indices where applicable. A malformed contract stops before dispatch. Each UTF-8 JSON document is limited to 64 KiB. Supply one object with unique keys. Answers contain a flat array `v` of finite numbers, an ordered string list `edge`, and nonblank strings `method` and `check`. Filter answers also require `actions` and `update_when`. Extra fields, markdown and numeric strings are rejected.

| Contract | Inputs and output order |
| --- | --- |
| [kinematics](kinematics.json) | Planar 2R with positive lengths, degrees for q and rad/s for dq. Return x,y, the row-major position Jacobian per radian, vx,vy, then two IK angle pairs for a regular target in (−180,180] degrees, positive elbow first. Classify the two probe points as `regular`, `singular` or `unreachable`. |
| [transform](transform.json) | Column vectors. AB maps B into A. Return the AC translation, point C in A, free vector C in A without translation, then point A in C. Classify the two matrices as `valid`, `reflection` or `nonorthogonal`. Orthogonality tolerance is 1e-8. |
| [filter](filter.json) | Scalar random walk, add Q before each observation. Update when NIS ≤ gate using Joseph covariance. Return posterior x,P pairs for all steps, then NIS for observed steps only, then the last step's effective gain (zero without update). Edge labels for equality and missing data are `update`, `predict_only`. Supply one of `update`, `reject`, `predict_only` per step in `actions`, plus `update_when` equal to `nis_le_gate`. See the [synthetic answer](filter-answer.json). |
| [numeric](numeric.json) | Provide known values, a nonnegative absolute tolerance for each and exact edge labels. No algorithm-specific inference. |

Robotics absolute tolerances are 1e-5 except 0.01 degrees for IK. Keep enough precision to preserve gate decisions. Checks include selected contradictory filter phrases. They cannot verify arbitrary prose or establish correctness outside the modeled problem.

For an authorized checked run, write the public or synthetic question independently with all inputs, units, order and allowed labels. Only the question and fixed instructions go to the client. The contract is never appended. Never use a generated answer as the reference or execute it as code.

## Local scalar filter

Run `ai-task filter --contract examples/validation/filter.json`. The optional `--local` flag enforces local execution. Read `answer.v` alongside `fields`. `NIS3` means the third time step even when the second measurement is missing. For this input its zero-based index is 9. Check the innovation and variance separately. The reference value is (10 − 10/9)² / (19/18 + 1) = 12800/333. An incorrect NIS may leave the gating decision unchanged.

For a rejected answer, `failed_fields` contains generated labels or structural locations only. `failed_indices` applies to the flat numerical array. `error_count` counts error categories, which can each cover several positions. When lengths differ, inspect the counts before trying to align values. Do not export history or retry for diagnostics.
