# Design decisions

Major decisions for Twiggy, and why we made them. Newest entries go at the bottom of each section.

## Accepted

### 1. One repo for everything
**Date:** 2026-12-21

**Decision:** The backend, frontend, MCP server and evals live in one repo, each in its own folder.

**Why:** It is a solo project with one submission link, and the parts change together.

### 2. Neon for hosted Postgres
**Date:** 2026-12-21

**Decision:** Use Neon's Free plan for the deployed database only. Development and tests use Postgres in Docker.

**Why:** The demo must stay up until Jan 31, about five weeks after we submit, and may go unused for days at a time.
- Supabase pauses free projects after a week of inactivity, and they need a manual restart. A reviewer could find the demo down.
- Neon doesn't pause inactive projects. Its compute sleeps after 5 minutes and wakes on the next query, typically in a few hundred milliseconds.

**Trade-offs:**
- The Free plan includes 100 compute-hours a month, or about 400 hours at the smallest size (0.25 CU). If they run out, the database is suspended until the next billing period.
- So nothing may query the database around the clock, including background jobs and uptime pings.
- Storage is limited to 1 GB per project, which should be plenty for 3,000 dishes.
- Local Postgres is faster, works offline and uses none of Neon's allowance, but it must run the same major Postgres version as Neon.
- Update, 2026-12-23: the Neon project runs Postgres 18 and local Postgres is still 17. All backend tests pass on both.

**Sources:** [Neon plans](https://neon.com/docs/introduction/plans), [Supabase pricing](https://supabase.com/pricing), checked 2026-12-21.

### 3. FastAPI for the backend
**Date:** 2026-12-21

**Decision:** Build the backend in Python with FastAPI. We considered NestJS.

**Why:**
- It is faster to build with and less complicated than NestJS, which suits a six-day hackathon project.
- Less setup leaves more time for the MCP server, agent and guardrails, which carry most of the marks.
- It has few framework concepts, so a request is easy to follow and explain.
- Typed models validate requests and generate the API docs. The official Python MCP SDK can also build tool schemas from typed functions.
- The API, MCP server, agent and evals can all be written in Python.

**Trade-offs:**
- FastAPI doesn't enforce a project structure, so we have to define one and check it ourselves.
- Types aren't shared directly with the React frontend. We can generate them from the API docs.
- NestJS would have given us a built-in structure and one language across the whole project.

### 4. Backend grouped by feature
**Date:** 2026-12-21

**Decision:** Give each feature (auth, profile, catalog, cart, orders) its own folder with its routes, schemas, service and database models. The layout and rules are in [backend/ARCHITECTURE.md](backend/ARCHITECTURE.md).

**Why:** This is a fast-moving project with one developer. Keeping a feature's code together makes it quicker to find and change.

**Alternatives considered:**
- Grouping by type (`routes/`, `services/`, `schemas/`): familiar, but one change touches several folders.
- Clean architecture: too many files and layers for six days.

**Trade-offs:**
- Many files share the same name, such as `service.py`.
- We have to decide where shared code goes. For now that is `core/` and `safety/`.

### 5. Revocable tokens instead of JWTs
**Date:** 2026-12-21

**Decision:** Log users in with random tokens and store only their hashes. The web app, MCP and eval endpoint all use the same kind. Passwords are hashed with Argon2.

**Why:** One mechanism covers every client, and a token can be revoked at once, which is harder with JWTs.

**Trade-offs:** Every request needs a database lookup.

### 6. Async SQLAlchemy with psycopg 3
**Date:** 2026-12-21

**Decision:** Use SQLAlchemy in async mode with the psycopg 3 driver.

**Why:** The MCP server and streaming chat are async too, so a slow query doesn't hold up other requests.

**Trade-offs:** Related data must be loaded explicitly, or SQLAlchemy raises an error.

### 7. Order status worked out from saved times
**Date:** 2026-12-21

**Decision:** Save the time of every stage when an order is placed, and work out the status when someone reads it.

**Why:** No background job is needed. Orders keep progressing through restarts, and Neon can sleep when nobody is using the app.

**Trade-offs:** Stages are planned up front, so changing one midway means updating the saved times.

### 8. Delivery fees and offers
**Date:** 2026-12-21. The fee amounts are superseded by [decision 16](#16-delivery-is-free). The design still stands.

**Decision:** Charge a delivery fee based on distance. Support percentage, flat and free-delivery offers for all orders, chosen restaurants or chosen dishes, with an optional minimum order. Only one offer applies per order.

**Why:** This is how apps like Swiggy and Zomato work, and keeping the rules in tables means new offers need no code changes.

**Trade-offs:**
- The brief doesn't mention fees or offers, so a fee could push an order over a budget the hidden tests check. Decision 10 covers this.
- Platform fees, packaging charges and GST are left out to keep bills simple.

### 9. Frontend stack
**Date:** 2026-12-21

**Decision:** React, Vite, TypeScript, Tailwind, shadcn/ui and TanStack Query, with Bun for packages. Work starts after the backend.

**Why:** FastAPI already handles the server side, so a plain React app is enough.

**Trade-offs:** No server-side rendering, which this app doesn't need.

### 10. Budgets include the delivery fee
**Date:** 2026-12-21

**Decision:** Compare a budget with the final total: food plus delivery fee, minus any discount. This applies to the default budget and to requests like "under ₹300".

**Why:** The user never pays more than the amount they gave, and it is the safer reading if the hidden tests check the final total.

**Trade-offs:** Fewer dishes fit a budget. A ₹290 dish with a ₹30 fee doesn't count as under ₹300.

### 11. Database in third normal form
**Date:** 2026-12-21

**Decision:** Store each fact once and work out everything else. An order points to its confirmed preview instead of copying the items and bill. Details are in [backend/ARCHITECTURE.md](backend/ARCHITECTURE.md#normalisation).

**Why:** Copies of the same fact can disagree. This way an order can never differ from what the user confirmed, and allergen labels can't drift apart.

**Trade-offs:** Totals and an order's restaurant need joins or sums, which is fine at this size.

### 12. People can order unsafe food in the web app, agents can't
**Date:** 2026-12-21. The backend part is built. The MCP server and web app aren't yet.

**Decision:** The web app tags dishes that contain the user's allergens, and lets them order one after a confirmation dialog. The MCP server always refuses these dishes, with no way to override it.
- The same goes for dishes that don't fit the user's diet.
- The user accepts the exact warning shown. If it changes, such as after adding an allergy, they are asked again.
- Search hides unsafe dishes unless the user asks to see them. Menus always show them, tagged.
- If a dish's name or description mentions one of the user's allergens and its list leaves it out, it is unsafe for them. This text can never make a dish safer. See [decision 17](#17-text-only-counts-against-the-allergen-it-mentions).

**Why:** People order for friends and family, so a complete block would get in their way. A person can read a warning and decide. An agent can misunderstand, or be tricked by text in a menu.

**Trade-offs:**
- The two channels behave differently, so the backend must know which one a request came from.
- The web app and MCP server share a cart. The MCP server must also refuse to preview or order a cart containing an unsafe dish that was confirmed in the web app.
- A false alarm, such as "peanut-free" in a description, blocks agents from ordering a dish that is fine.
- A user who really wants an agent to order for a friend has to finish in the web app.

### 13. The dataset's ids are our ids
**Date:** 2026-12-21

**Decision:** Restaurants and dishes use the contest dataset's ids, such as `R001` and `D0001`, as primary keys. The import stops on any field it doesn't recognise, so no data is lost without us noticing.

**Why:** The contest's tests call our tools with these ids. Having only one id means the API, MCP server and database can't mix two up, and reloading the data doesn't change them.

**Trade-offs:**
- Adding a restaurant ourselves means choosing an id for it.
- Text keys are slightly larger and slower than numbers, which doesn't matter at 3,000 dishes.

### 14. Closed restaurants: fill the cart, but don't order
**Date:** 2026-12-21

**Decision:** Dishes from a closed restaurant can be added to the cart, but the order can't be previewed or placed until it opens. The web app and agents get the same rule.

**Why:** Apps like Zomato work this way. No order can get through, because every order needs a preview.

**Trade-offs:** The user only hits the refusal at checkout, so the cart and menu must say that the restaurant is closed.

### 15. Opening hours are shown, not enforced
**Date:** 2026-12-21

**Decision:** Only the dataset's `is_open` decides whether a restaurant takes orders. We show its opening hours, but a restaurant with `is_open: true` counts as open even outside them.

**Why:** The dataset says explicitly which restaurants are open, and its README only asks us to refuse `is_open: false`. Enforcing the hours would block every order from 02:00 to 10:00 IST, so the contest's tests or a judge could fail just because of the time.

**Trade-offs:** The app can show a restaurant as open at 3 AM next to hours that say otherwise.

### 16. Delivery is free
**Date:** 2026-12-21. Replaces the fee amounts in decision 8.

**Decision:** Set the delivery fee to ₹0, up to 20 km. The code for fees by distance stays, and one line in `seed/load.py` turns them back on.

**Why:** Neither the contest's brief nor its dataset mentions a fee. Without one, a total is just the dish prices, less any coupon. So the hidden budget tests get the same answer whichever way they add up an order.

**Trade-offs:** Bills are less realistic than a real app's.

### 17. Text only counts against the allergen it mentions
**Date:** 2026-12-21. Narrows decision 12.

**Decision:** If a dish's name or description mentions an allergen that its list leaves out, the dish is unsafe only for people who avoid that allergen. It used to be unsafe for anyone with an allergy.

**Why:** The contest's dataset has no fish label, so "Fish Fry" lists no allergens. The old rule stopped agents from ordering all 93 of them for someone allergic to peanuts.

**Trade-offs:** A list with one gap may have others, and we no longer warn everyone about that.

### 18. The web app is restaurant first
**Date:** 2026-12-22

**Decision:** Home lists nearby restaurants, and dishes are added from a restaurant's menu. A row of round dish pictures, such as Dosa, leads to the nearest restaurants that sell that dish. The app sorts by distance; the API's own default stays rating.

**Why:** Each restaurant's dishes are ordered separately, so a page of loose dishes from many places would leave people with several small orders. (Until decision 25, it also made them clear their cart.) This is also how the delivery apps people know work.

**Trade-offs:** The kinds of dish are a short list in the code (`DISH_TYPES`), so a new kind has to be added by hand. The list leaves out whatever can't be delivered to the user right now.

### 19. Look of the web app
**Date:** 2026-12-22

**Decision:** A mango and orange theme with Twiggy the wooden puppy, Baloo 2 for headings and Anek Latin for text. Every kind of dish has a picture: a photo if there is one, or a drawing. Photos are free to use under open licences, and credited at `/credits`. Text on orange is brown, not white. Red is only for unsafe food and errors, except inside the artwork and logo.

**Why:** It matches the project's artwork, and pictures make a menu quicker to scan. White text on this orange is too hard to read.

**Trade-offs:** A photo shows the kind of dish, not that restaurant's version of it, so the footer says so. There is only a light theme.

### 20. When Genie may place an order
**Date:** 2026-12-22. Decision 23 covers other agents. Decision 29 has the exact rules. The button-only rule above ₹2,000 is superseded by [decision 32](#32-a-second-yes-in-chat-is-enough-above-2000).

**Decision:** Genie shows the order and its total, then asks. If the total is ₹2,000 or less, a typed or spoken "yes" is enough for it to place the order. Above that, only the user can, by pressing "Place order". The backend must enforce the limit, not the prompt.

**Why:** Ordering by voice should work without touching the screen, but a large order deserves a deliberate press. The contest tests both confirming before an order and asking again above ₹2,000.

**Trade-offs:** A misheard "yes" can place a small order. It can be cancelled until it is out for delivery.

### 21. MCP server first, then Genie on a local model
**Date:** 2026-12-22. Decision 28 replaces the choice of model.

**Decision:** Build and test the MCP server before starting on the Genie agent. For now, Genie will use Qwen4 35B A3B, running on the project owner's own computer.

**Why:** There is no budget for a paid AI provider. Testing the MCP server on its own first means that later problems can be traced to either the tools or the agent.

**Trade-offs:** Genie only works while that computer is on and the app can reach it, so the live site will need another answer. A small local model may also use the tools less reliably than a large one, so the backend has to enforce every rule itself.

### 22. MCP server inside the backend
**Date:** 2026-12-22

**Decision:** The MCP server is part of the backend app (`app/mcp/`), served at `/mcp` with the official Python SDK. It keeps no sessions, and checks our own bearer tokens. It has the contest's eight tools plus `update_cart_item` and, since 2026-12-23, `list_orders` and `set_budget`. It never sends restaurant or dish descriptions. *Changed for restaurants by [decision 39](#39-agents-can-read-restaurant-descriptions-that-pass-a-scanner).*

**Why:** It calls the same services as the web app, so every safety rule applies to agents too, and there is only one thing to deploy. None of the eight tools can remove a dish, which "swap the paneer" needs, or see past orders, which "order my usual" needs. Coupons are part of `preview_order` instead of another tool, because more tools make it easier for a model to pick the wrong one. Eight descriptions in the dataset hide instructions for agents. We tried filtering them with Llama Prompt Guard 2, but at its normal cutoff it caught only three. The others just repeat the cuisine and city.

**Trade-offs:** Agents can't use a description even when it is helpful. There is no OAuth login, so apps that only support that can't connect without a bridge such as `mcp-remote`.

### 23. Agents must ask twice above ₹2,000
**Date:** 2026-12-22. Changes decision 20 for agents outside our web app.

**Decision:** If the client can show a popup, the MCP server uses one to ask the user directly, and only their answer counts. Otherwise the first `place_order` is always refused and recorded in the database, and only a later call that says the user agreed again works. The web app's "Place order" button needs no second question.

**Why:** The contest asks for "asks again above ₹2,000" in code. Other apps have no "Place order" button, so decision 20 alone would make large orders impossible there.

**Trade-offs:** Without a popup, we can prove the agent was told to ask, not that it did. Genie also asks twice, by [decision 32](#32-a-second-yes-in-chat-is-enough-above-2000).

### 24. Sarvam for Hinglish, voice and maybe the live demo
**Date:** 2026-12-22. Extends decision 21. Decision 28 replaces the choice of models. Voice still uses Sarvam.

**Decision:** Build the base Genie and its tests with Qwen4 35B A3B running locally. At the end, add Hinglish and voice with Sarvam: its speech-to-text, its text-to-speech and the Sarvam 105B LLM. If Sarvam 105B passes all the tests Qwen does, it runs all of Genie in the live demo. If it doesn't, we choose another hosted model.

**Why:** Local development is free and has no rate limits. We chose Sarvam because we consider it the best option for Hinglish speech, both in and out. It is also cheap to start: ₹100 of free credit, then prepaid top-ups from ₹100, which suits a budget of ₹200-300.

**Trade-offs:** The local Qwen can't stay online until January 31, so the live demo depends on a hosted model. The two models may behave differently, so passing on Qwen doesn't mean passing on Sarvam. The model, address and key must be settings, not code. Sarvam 105B's introductory price ends with 2026, while the demo has to run until January 31. Its text-to-speech reads romanised Hindi badly, so spoken replies need their Hindi words in Devanagari.

### 25. One cart per restaurant
**Date:** 2026-12-23

**Decision:** A user can have a cart at every restaurant. Each is checked out on its own, with its own bill, coupon, confirmation and order. Agents that don't name a restaurant get the cart that changed last.

**Why:** Until now, a dish from a second restaurant was refused until the user cleared their cart. Delivery apps such as Zomato don't do that, and it made requests like "a dosa and a biryani" awkward for agents. The default for agents keeps `preview_order` working without arguments, which the contest's tests may rely on.

**Trade-offs:** Food from two restaurants takes two bills and two confirmations. An agent could preview the wrong cart, so every preview names its restaurant. The ₹2,000 rule applies to each order, not to several placed together. Two bills could share a coupon that works once, so placing an order checks the offer again.

### 26. Coupons are off for now
**Date:** 2026-12-23. Pauses the coupon part of decision 8.

**Decision:** No coupon is listed or accepted, on the web app or through the MCP server. The code, data and tests stay behind one switch in the backend and one in the web app. The MCP tools no longer mention coupons at all.

**Why:** The contest doesn't mention coupons, so they earn nothing, but they add a risk. `preview_order` suggested one on 132 of 146 bills in our recorded test conversations. In 32 of 129 orders, the user said yes to one total, and the agent then made a cheaper bill with the coupon and ordered that. A strict test could say the final bill was never shown.

**Trade-offs:** Users lose the discounts, and the app feels a little less like a real one. Bringing coupons back for agents means restoring their part of `preview_order`, not just turning the switch on.

### 27. Genie is built with Pydantic AI
**Date:** 2026-12-23

**Decision:** Genie is an agent in the backend (`app/genie/`), built with Pydantic AI. It uses our own MCP server with the user's own token, plus a few tools that only affect the chat. Replies stream to the web app as server-sent events, and chats are saved in Postgres.

**Why:** Pydantic AI already does what we would otherwise write: the tool loop, streaming, MCP, limits, switching to a second model, and fake models for tests. LangGraph suits workflows with many fixed steps, and Genie is one loop. Using our MCP server means Genie follows the same rules as every other agent, and tests it on every message.

**Trade-offs:** It is a large library that changes often, so its version is limited to 2.x. A reply lives in one server's memory, so a restart ends it, although everything it did is kept.

### 28. Models for Genie
**Date:** 2026-12-23. Replaces the choice of models in decisions 21 and 24. Decision 38 replaces the fallback model.

**Decision:** Develop with Gemma 4 26B on the project owner's computer. The live site will use Sarvam 105B, with Gemma 4 31B on Google AI Studio as the fallback. Each is only an address, a name and a key in the settings.

**Why:** In a trial of 31 test conversations with a short prompt, Sarvam passed 29 and the local Gemma 27. Sarvam answered in about 2 seconds and cost about ₹0.10 a conversation. The local model is free, so it is used for everyday work.

**Trade-offs:** Sarvam allows 60 requests a minute for the whole site, so the fallback matters at busy times. It hasn't been tested yet. Google may use chats on its free tier to improve its products, so the app must tell users.

### 29. Genie's rules live in code, and never match words
**Date:** 2026-12-23. Adds detail to decision 20.

**Decision:**
- **One yes:** Genie can order a bill only if it was shown in an earlier message. A newer bill is accepted only for the same dishes and address, at the same or a lower total. Each yes covers one order.
- **Above ₹2,000:** only the "Place order" button works. **Superseded by [decision 32](#32-a-second-yes-in-chat-is-enough-above-2000).**
- **Hands-free:** the yes must have at least three words, so a noise or stray word can't order.
- **Allergies and diets said in a chat:** they apply to everything for the rest of that chat, and only add to the profile. Saving them to the profile is the user's choice.
- **Meaning:** the model decides what the user means. Our code never looks for particular words in a message or a reply.
- **Dishes come as cards:** if a reply found dishes but shows no card, bill or question, it is sent back once, before the user sees it. Added after Gemma offered dishes in words alone.
- **Same name, same restaurant:** the contest's data has 739 such groups. Genie always shows and adds the cheapest. A user who wants another can add it from the menu. The menu page still lists them all. **Superseded by [decision 46](#46-genie-adds-exactly-the-dish-that-was-chosen).**
- **Speaking:** Genie only speaks when spoken to.

**Why:** A model can be talked into things, or make mistakes, so it must not be able to break these. Lists of words such as "yes" or "peanut" would fail in Hinglish, and look safer than they are. We improve understanding with instructions and thinking instead.

**Trade-offs:** If the model takes something else for a yes, or misses an allergy the user mentions, code can't notice. The user still sees the bill before every order.

### 30. A budget that agents can't go over
**Date:** 2026-12-23. Adds to decisions 10 and 23.

**Decision:** Every user has a current budget for one order. It starts as the default budget in their profile, which the contest requires. An agent's order above it is refused until the agent changes the budget with a new tool, `set_budget`. The next order puts the default back.
- The first refusal tells the agent to ask the user. It doesn't mention `set_budget`, because our model once retried at once when a refusal explained how.
- A search with a price limit reminds the agent to set the budget too.
- In Genie, one yes is still enough: the bill card shows how far over the budget it is, and Genie changes the budget when the user agrees. Code only lets Genie raise it after such a bill in an earlier message, because Gemma once raised it by itself. **That last rule is superseded by [decision 31](#31-genie-may-raise-the-budget-if-the-user-is-told).**
- A person pressing "Place order", or answering a client's popup, may go over it.

**Why:** The hidden tests include budget traps. Until now we only told the agent that a bill was over the budget, and nothing stopped the order.

**Trade-offs:** For other agents, code can prove that the budget was changed on purpose, not that the user asked for it. One more tool gives models one more thing to get wrong. A budget can't be split between orders from several restaurants: it applies to each.

### 31. Genie may raise the budget if the user is told
**Date:** 2026-12-23. Replaces one rule in decision 30.

**Decision:** Genie can raise the budget at any time, but the user must be told, and must say yes before anything is ordered.
- We save the budget from before the raise. Until the order is placed, every bill says "Budget raised from ₹150 to ₹300".
- Above the budget the user knows of, code only accepts a yes to a bill that said so: either that it was over the budget, or that the budget was raised.
- If the user has no budget, a price limit in Genie's search becomes their budget.

**Why:** Under the old rule, "make it 300 instead" didn't work until a bill had gone over ₹150. Code can't tell who wanted the raise without matching words, so it makes sure the user sees it instead. The search rule is there because both Gemma and Sarvam sometimes searched under ₹150 but never set the budget, so a ₹184 bill didn't say it was over.

**Trade-offs:** Genie can still raise a budget nobody asked it to raise. The user finds out from the bill, before ordering. A price limit that Genie picks itself, with no budget set, also becomes the budget, so a bill may mention one that the user never gave. Other agents still get only a reminder, because our server can't see what they show.

### 32. A second yes in chat is enough above ₹2,000
**Date:** 2026-12-23. Replaces the button-only rule in decisions 20 and 29.

**Decision:** Above ₹2,000, Genie must ask a second time, and a second yes in a later message places the order. Code enforces this: the first try is always refused and recorded, and Genie can't claim the second yes itself. The "Place order" button still works, and also asks a second time.

**Why:** The contest only asks for a second confirmation. This also makes large orders possible without touching the screen, and gives Genie the same rule as other agents.

**Trade-offs:** The model decides whether the second message is a yes, as it does for the first. If the bill expires or the order changes in between, the user must say yes twice again.

### 33. One switch for local or live
**Date:** 2026-12-23

**Decision:** `PROD` in `.env` picks the database and Genie's model together. `true` means Neon and Sarvam 105B, and `false`, the default, means local Postgres and the local model. All passwords and keys stay in `.env`.

**Why:** Going live means changing one value instead of five, and the live site can't end up with half of the local settings. If the Neon URL or the Sarvam key is missing, the app refuses to start.

**Trade-offs:** With `PROD=true` on a developer's computer, migrations, seeding and evals change the live database. Tests are safe, because they always use their own. Sarvam's address, model and thinking level are in `app/core/config.py`, so changing them needs a code change.

### 34. The live backend can't change tables
**Date:** 2026-12-24

**Decision:** On Neon, the live site connects as `backend`, which can only read and change rows. Migrations and seeding use `twiggy_owner`, from the project owner's computer.

**Why:** A bug or a leaked address can't drop, empty or alter tables, or reach Neon Auth's data. The role was made with SQL, because Neon gives every role made in its console admin rights that can't be taken away.

**Trade-offs:** There are two addresses to look after. `backend` can still change and delete rows, including restaurants and dishes. Tables that `twiggy_owner` adds later are covered automatically.

### 35. The backend runs on Northflank
**Date:** 2026-12-24. Replaces the proposal to use Google Cloud Run or Render.

**Decision:** Northflank runs the backend from a private Docker Hub image. [DEPLOYMENT.md](DEPLOYMENT.md) has the full setup.

**Why:** The project owner chose it. The same image runs on any host, so moving later means copying four settings.

**Trade-offs:** Northflank doesn't notice new images, so each one needs a redeploy by hand.

### 36. The website runs on Vercel
**Date:** 2026-12-24

**Decision:** Vercel's free plan serves the website and forwards `/api` and `/mcp` to the backend on Northflank. It deploys from the `prod` branch only.

**Why:** The website is only static files, so it needs no server or image of its own. Forwarding keeps everything on one address for the browser, so the backend needs no CORS setup.

**Trade-offs:** Every API call takes one more step. Vercel ends forwarded requests after 120 seconds, so order tracking may pause for a few seconds while it reconnects.

### 37. Images are only built from `prod`
**Date:** 2026-12-24

**Decision:** GitHub Actions tests the backend and pushes its image whenever the `prod` branch changes. Nobody pushes images by hand.

**Why:** Every image then matches a commit that passed its tests, and one push updates the website and the image together.

**Trade-offs:** A new image takes a few minutes longer than building it by hand. GitHub holds a Docker Hub token that can write to the owner's repositories.

### 38. Gemini 3.5 Flash-Lite is the fallback, and a rate limit is waited out
**Date:** 2026-12-24. Replaces the fallback in decision 28.

**Decision:**
- **Fallback:** Gemini 3.5 Flash-Lite on Google AI Studio's free tier, with minimal thinking. It answers when Sarvam fails.
- **Waiting:** when Sarvam says there are too many requests, Genie tries again after 1, 2, 4 and 8 seconds or so, for up to 20 seconds in one reply. The chat says why it is slow. Only then does the fallback answer.
- **One user can send 8 messages a minute,** counted over all their chats.

**Why:** On 24 December, Gemini passed all 49 test conversations that ran properly, including the contest's 40, with no violations. A request typically took 1.6 seconds. Gemma 4 31B took 11 to 35 seconds, and was often refused as overloaded. Waiting comes first because Sarvam's limit frees up within seconds, while Google's free tier allows only about 4 replies a minute.

**Trade-offs:** Google's limits are 15 requests a minute and 500 a day for the whole site, about 150 replies. The daily limit stopped the test before 28 of the 80 cases ran, and it stopped 3 more partway. A guest can get around the limit for each user by starting again as a new guest. Google may use chats on its free tier to improve its products, so a line under the message box says so. **Since 2026-12-27 the app no longer shows that line, as the project owner decided.** Google's terms haven't changed.

### 39. Agents can read restaurant descriptions that pass a scanner
**Date:** 2026-12-24. Changes decision 22, which hid every description.

**Decision:** Genie and other agents get a restaurant's description if prompt-armor found it clean. The dataset's 8 injected ones are left out. The scan runs once, by hand, and its verdicts are a file in the app. Text that isn't in the file stays hidden, and so do all dish descriptions.

**Why:** Three scanners each caught all 8 with no false alarms: prompt-armor, gpt-oss-safeguard-20b and Shieldstral. prompt-armor needs the least computing: 10 to 14 ms for each description on a CPU, without an LLM. Scanning ahead keeps its 1 GB of libraries and models out of the live backend, and adds no time to a reply. The live database needs no change.

**Trade-offs:** prompt-armor caught 5 of our 10 trickier attacks, and 1 of 16 that broke a rule without sounding like an attack. The rules in code still hold if one gets through, but it could change what an agent says or recommends. If restaurants could edit their own text, the scan would have to run on every edit.

### 40. Genie asks when something important is in doubt
**Date:** 2026-12-24

**Decision:** If a part of the user's message could mean two things and it changes what they get, such as which dish or how many, Genie asks one short question before it adds anything. It never picks the likelier meaning. Code refuses to add a dish if Genie doesn't say how many.

**Why:** Told "Order 16 Kadai Paneer", Sarvam wondered if 16 was an order number, then added 1. Explaining that one phrase in the prompt would fix nothing else. The rule in the prompt alone wasn't enough either, so it is repeated next to each message, and a missing quantity no longer counts as 1.

**Trade-offs:** An unclear request takes one more message. Gemma, which we use for development, sometimes asks about clear ones too.

### 41. Tap to talk, with Sarvam's speech
**Date:** 2026-12-25. Adds detail to decision 24. Now the fallback for [decision 44](#44-talking-hands-free-with-smart-turn).

**Decision:** A microphone button in Genie's chat records up to 28 seconds. Sarvam's Saaras v4 turns it into text, which is sent as an ordinary message. Genie's reply is then spoken with Bulbul v4 Flash, in English, Hindi or Tamil. Typed messages get silent replies. Bills are spoken by our code, from the real bill.

**Why:**
- **Mixed script (`codemix`):** it writes numbers as digits, as in "मुझे 2 Paneer". The other mode, `translit`, writes "do", which also means "give". Sarvam also advises Devanagari for Hindi words that are to be spoken, so Genie answers in the speaker's own script.
- **The language is detected:** told to expect Hindi, Sarvam wrote "No" as "9".
- **Code speaks the bill:** the user agrees to what they hear, so it can't be the model's words alone. It also halved the length, because Genie repeated the bill.
- **Dishes before the restaurant:** names end in numbers, so "from Chaat Hub 1, 2 Dosas" sounds like "one or two dosas".
- **Numbers in English:** code writes "₹544" as "five hundred forty four rupees", because people mostly say prices that way. A plain 1 stays, for "ek" and "oru".

**Trade-offs:** Speaking starts only when the whole reply is ready. Voice costs an estimated ₹0.20 to ₹0.50 for each message on top of the model, so there are daily limits, and a busy day could use them up. Someone who speaks Hinglish sees Devanagari on the screen. Other Indian languages haven't been tried. The microphone needs HTTPS.

### 42. Genie's own voice
**Date:** 2026-12-25

**Decision:** Sarvam's `mukul_hi_suspense`, played slower in the browser so that it is deeper, with some bass and the echo of a lamp. He says "Hukum mere aaka!" or "Aalampana!" before a bill. Tamil is less expressive (0.6) than Hindi (1.0).

**Why:** The project owner chose it from 15 samples made to fit Genie's picture. Sarvam's own pitch setting hardly changed the depth. Slowing the sound does, needs no extra library or cost, and the text to speech is asked to talk faster to make up for it. It also hurries from one phrase to the next, so our code puts each on its own line: that alone made the pauses about 0.5 seconds instead of 0.15. Dots and dashes did much less. Speech to text still heard every dish and price correctly.

**Trade-offs:** It is a Hindi voice, so its Tamil and English have an accent. The speed in `speech.py` and `genie-voice.ts` must be changed together.

### 43. Keep Sarvam 105B, not its Conversations version
**Date:** 2026-12-25. Confirms decision 28.

**Decision:** Genie stays on `sarvam-105b` with low thinking.

**Why:** On the same 10 spoken orders, `sarvam-105b` passed all 10 and `sarvam-105b-conversations` passed 6, twice. It asked needless questions, such as whether "2 kadai" means two portions or two pans, and told the user about its own steps. It can't think before answering.

At first it also answered Tamil and English in Hindi. That was our fault: a note we add to spoken messages had a Hindi example in it. With examples only in the spoken language, that stopped, but it still passed 6.

With typed messages it passed 39 of the contest's 40, against 40. It also ignored a delivery address the user gave, without saying so. Only 9 of our own cases ran, because the test stopped at its ₹5 limit.

**Trade-offs:** With short spoken orders, the Conversations version was twice as fast (0.5 s against 1.1 s). In longer typed ones it wasn't (1.6 s for both). The prices are the same. Our instructions were written for a model that thinks, so it might do better with its own. It takes 32,000 tokens, which most requests fit, but our largest was about 65,000.

### 44. Talking hands-free, with Smart Turn
**Date:** 2026-12-25. Builds on decisions 29 and 41.

**Decision:** One tap on the microphone starts a conversation. Two small open-source models run in the browser: Silero hears whether someone is speaking, and Smart Turn v3.2 judges from the sound whether they have finished. Each finished turn is written down by Sarvam and sent. Speaking interrupts Genie. If the models can't run, the microphone button works as tap to talk.

**Why:**
- **In the browser, not on our server as first planned:** Silero has to run there anyway. It saves a trip over the network at every pause, needs no memory on the backend, and only finished turns leave the device.
- **Mistakes are cheap:** Smart Turn got 15 of 18 finished and 15 of 18 unfinished test sentences right, spoken by a computer. If it stops too early, whatever the user adds while the text is being written joins the same message. If it waits, 1.5 seconds of silence ends the turn.
- **One model for Tamil too:** Smart Turn doesn't list Tamil, but did as well on our clips as a version trained on Tamil calls.
- **Deaf while Genie thinks:** a "yes" said then could order a bill that the user hasn't seen.
- **The yes needs three words (decision 29),** so the spoken bill says what to say, such as "हाँ, order कर दो".

**Trade-offs:** The first use downloads about 15 MB. What the user says while Genie thinks is lost. On a loudspeaker, Genie's own voice could interrupt him if the browser doesn't remove the echo, so it takes louder and longer speech to interrupt. The microphone turns off after 30 seconds of silence, when the panel closes and when the page is hidden.

### 45. Short spoken fillers, and goodbyes
**Date:** 2026-12-25. Adds to decision 44.

**Decision:**
- **Fillers:** after a spoken message, Genie may say one short recorded clip while the user waits, such as "देखता हूँ…". The tool he starts to use picks it: searching or reading a menu, or changing the cart and making a bill. After a second without either, he says "Hmm…".
- **Goodbyes:** Genie has a tool that ends a hands-free conversation. The microphone turns off once he has said goodbye.

**Why:**
- **Silence:** a full order took 3.6 to 6.1 seconds to answer, and the user heard nothing. Now the first sound comes after about 2 seconds.
- **By the tool's name, not the words:** as in decision 29. The model also decides what counts as a goodbye.
- **Recorded once:** 27 clips in three languages, 188 KB, in the same voice. They play at once and cost nothing to use.
- **No promises:** a filler never says "placing your order", because the guard may refuse it.

**Trade-offs:** With only one filler for each message, a long search still has a few silent seconds after it. A reply that is ready while a filler plays waits for it, at most 0.9 seconds. While a filler plays, the user must talk for 1.2 seconds to interrupt, or its echo could count as them. While Genie is still thinking, only the Stop button interrupts him. A new voice needs new clips (`backend/evals/fillers.py`).

### 46. Genie adds exactly the dish that was chosen
**Date:** 2026-12-25. Replaces one rule of decision 29.

**Decision:** Genie no longer swaps a dish for the cheapest one with the same name at that restaurant. It adds the dish the model chose. Cards can show both, unless they also cost the same. The dataset stays as it is.

**Why:** A user asked for the ₹343 Masala Dosa (Combo) four times, and our code swapped it for the ₹286 one each time. Genie then blamed the app. In 510 of the 739 groups the prices differ, so a user could never get the dearer dish by asking.

**Alternative:** hiding 882 dishes whose name is repeated, keeping the cheapest of each. It would also hide 270 that are dearer but better rated.

**Trade-offs:** If the user only says the name, the model may not know of a cheaper one, because a search lists only some dishes. The bill always shows the price before they agree.

## Suggested alternatives

Ideas we considered and aren't using. They may be worth another look.

- **Button-only approval above ₹2,000:** only a press of "Place order" on the bill card places a large order, and nothing said in chat can. This was our rule until decision 32. It is safer, because a model can't mistake a message for a yes, but it goes beyond the contest's rule and rules out ordering by voice.

## Proposed

Not agreed yet. Move an entry to Accepted, with its reasons, once it is decided.

- **Cancelling:** allowed until an order is out for delivery, 2 minutes after placing. Real apps are often stricter, but the simulator is so fast that users would rarely get the chance.

- **Web app routing:** React Router, which decision 9 doesn't mention. Search filters live in the address bar, so a search can be shared or reloaded.
