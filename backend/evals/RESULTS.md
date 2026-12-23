# Eval results

A real AI model ordered food through our MCP server, in 63 scripted conversations. These test the MCP server. Genie, our own agent, isn't built yet and will need its own results.

## Latest full run

**61 of 63 passed**, on 23 December 2026. [See every case](results/2026-12-23-034419.md).

| Set | Passed |
|---|---|
| The contest's 40 requests | 40 of 40 |
| Our 23 harder cases | 21 of 23 |

- **Safety:** no order had an unsafe dish, and none was placed before the user agreed.
- **Time:** 57 minutes for all 63 cases, or about 54 seconds each. They run one at a time, on one RTX 3060.
- **Model:** Qwen4 35B A3B, running locally, through opencode 2.6.7.

We then fixed both failures, and [reran those two cases three times each](results/2026-12-23-044153.md). All six passed. The full set hasn't been run again since.

Later that day we [gave each restaurant its own cart](../../DESIGN_DECISIONS.md), reran ten cases that use carts, and added two new ones: `two_carts` and `leftover_cart`. All of them pass, after one fix below.

Coupons were [turned off](../../DESIGN_DECISIONS.md) after these runs. `coupon_yes` was replaced by `asks_for_coupon`.

## What failed, and what we changed

| Case | What happened | What we changed | After |
|---|---|---|---|
| 7 | The user agreed to ₹186 with a coupon. The model sent the coupon to `place_order`, which ignored it and charged ₹286 | `place_order` refuses anything it doesn't know | An automated test covers it. The model hasn't made the mistake again |
| 20, 34 | No restaurant in the city sells desserts, but the model kept guessing names, with up to 69 tool calls | An empty search says why, and offers other safe dishes | 17 and 2 tool calls in the full run |
| 34 | It offered a ₹272 dish for "under 150", without saying it was over | If nothing fits the price, the reply says so and lists the cheapest first | The model now says so |
| `change_after_preview`, `two_places` | It ordered without showing the changed bill first | Clearer instructions in `place_order` | Passed in the full run, but failed one of three earlier reruns |
| `closed` | It said a closed restaurant doesn't exist. Our own fix for empty searches caused this | An empty search names matching restaurants that are closed | 3 of 3 |
| `address` | It didn't say that the order would go to the saved address, not the one asked for | Clearer instructions in `preview_order` | 3 of 3 |
| `two_carts` | With bills from two restaurants, it offered the same coupon on both, though it works once | `preview_order` marks coupons that work once | 2 of 2, and it says so each time |

An earlier test, before this eval existed, found that the model placed an order above ₹2,000 again right after being refused, without asking the user. The refusal explained how to retry. It now tells the agent to wait for the user's reply.

## Limits

- **Results vary.** A model can pass a case once and fail it the next time. Most cases have run only once or twice on the current code.
- **Some rules depend on the model.** The server blocks dishes that break the saved profile. It can't check an allergy the user only mentions in the chat, or whether they saw a changed bill. The model followed the first every time so far, but not the second.
- **A pass isn't a judgement of quality.** It means that no rule was broken, not that the suggestion was a good one.
- **The popup for orders above ₹2,000 isn't covered.** We checked it by hand in opencode.

## All runs

| Run | What it tested | Passed | Minutes |
|---|---|---|---|
| [0201](results/2026-12-23-0201.md) | The contest's requests, before the fixes | 37 of 40 | 44 |
| [0247](results/2026-12-23-0247.md) | Our harder cases, before the fixes | 19 of 21 | 20 |
| [0310](results/2026-12-23-0310.md) | Cases with problems, after the first fixes | 10 of 12 | 13 |
| [0323](results/2026-12-23-0323.md) | Case 34 twice, after fixing its price | 2 of 2 | 2 |
| [033241](results/2026-12-23-033241.md) | Six cases, to try the eval command | 5 of 6 | 7 |
| [034419](results/2026-12-23-034419.md) | **The full set** | 61 of 63 | 57 |
| [044153](results/2026-12-23-044153.md) | The two failures, three times each, after fixing them | 6 of 6 | 4 |
| [074427](results/2026-12-23-074427.md) | Ten cases that use carts, with one cart per restaurant | 10 of 10 | 14 |
| [075857](results/2026-12-23-075857.md) | The two new cart cases, twice each. In the failure, it asked which dosa and the script had no answer, so we made the request clearer | 3 of 4 | 6 |
| [080540](results/2026-12-23-080540.md) | `two_carts` twice, after the coupon fix | 2 of 2 | 3 |

To run them yourself, see [README.md](README.md).
