@AGENTS.md

# The website

Next.js App Router, TypeScript and Tailwind. Two public pages: the landing page (`/`) and the result on real data (`/results`). The hosted app's pages are under `/app`, behind the login at `/login`. New people sign up at `/signup`.

- Check with `npm run lint && npm run build`, then look at the page at phone, tablet and desktop width.
- Avaya wants only real data on the site (2026-12-30): no invoices, no made-up examples, no live demo. The order of the landing page: hero with the setup prompt, how it works, the three answers, the real result, start. Details belong on `/results`.
- Few numbers, and only real ones from `src/lib/training-run.json`. The text behind them belongs to a company, so it is never shown.
- Every page outside the app is blue and cream; the app is dark. A chart takes its colours from the ground it stands on (`--text`, `--accent`, `--bg`), so the same one works on both. Use the colours defined in `src/app/globals.css`, named by their role; don't add new ones in a component. Yellow is the small model, and nothing else. The landing page has square corners, few and small words, and one thing that moves on each screen: the scale at the top, then the belt of "how it works". The scale next to the three answers moves only when someone picks one, and the two scenes at the end play once: the small model climbs the stairs (`Climb.tsx`), and carries a letter along the prompt box (`PromptWalker.tsx`). The ground under the stairs goes on as the start section and the footer, so keep those three in one colour. Avaya wants no test details there (how many questions, how it was tested): the page says what we do, and `/results` has the proof and the limits. Where blue meets cream, `Fade.tsx` breaks one colour up into the other. Its first screen holds only the headline, one line, the prompt and the scale: everything about the two prompts is in the start section.
- Its pictures are drawn in `src/components/home/`: `sprites.ts` has one letter per pixel, and `PixelArt.tsx` turns a picture into SVG. The moving ones are flip books: `weighingScene.ts`, `beltScene.ts`, `answerScene.ts` and `climbScene.ts` draw any frame, and `useFrames.ts` plays them while the picture is on screen. They stand still for people who ask for less motion. Headings are real text in the pixel font Jersey 15 (`Heading` in `parts.tsx`, `.heading` in `globals.css`); the first one on a page has a hard shadow. All other text is Geist. `opengraph-image.png` repeats the first heading. A drawn pixel is `--u` wide, one size per section, so never scale one picture alone.
- The logo and the name are one drawing, in `src/components/Logo.tsx`. The name is thin and large, in Oxanium, so it stands apart from the heavy headings. The small arrow is yellow, but blue on cream, where yellow is too pale (`--logo-small`). `icon.svg`, `favicon.ico`, `apple-icon.png` and `opengraph-image.png` in `src/app/` repeat it, so change them together.
- Its words repeat three limits from `swapdown.toml`: 120 questions, no answer under 100, and calls deleted after 30 days. Change both together.
- Every view that loads data needs a loading, an empty and an error state. Respect reduced motion.
- Never show a button for something that doesn't exist yet.
- The public pages call no server. The router's demo API still exists in the kit, but the site does not use it.

## The hosted app's pages

- They exist only when `SWAPDOWN_APP_API_URL` is set. Without it, `/login`, `/signup` and `/app` are a 404 and the header has no "Log in". On Vercel it goes with `SWAPDOWN_PROXY_SECRET`, and both must be set before the build.
- Login and sign-up (`AuthPage.tsx`) use the landing page's pixel heading and moving scale: Google first, then as few fields and words as possible. Their fields and buttons are in `authStyles.ts`.
- Next.js keeps the page someone came from in the document, hidden. So a `:has()` rule on `body` must skip hidden pages, as the two in `globals.css` do.
- The browser calls `/app-api/...` on this same site and `src/proxy.ts` passes it on, so the login cookie needs no cross-site rules. Use `useApp` and `callApp` from `src/lib/app.ts`. A 401 sends the visitor to `/login?next=…` and back afterwards.
- Avaya wants them sober, organised and readable, with no decoration and no motion beyond the sidebar folding. Each page answers one question: Traces (what did my app ask?), Jobs (can a cheaper model do it?), Connect (how do I send calls?). On a job, the answer comes first and the proof is behind its tabs.
- The sidebar is beUI's Animated Sidebar (MIT), copied into `src/components/motion/`; ESLint skips three rules there. Our own menu is `src/components/app/Menu.tsx`. Its colour names are in `globals.css`.
- Build a page from `parts.tsx` (title, card, facts, tabs, empty and loading states), `Table.tsx` and `Answer.tsx` before writing something new. An opened trace or job is `?open=<id>` in the address, and a job's tab is `&view=`, so the browser's back button works.
- `src/lib/messages.ts` reads saved conversations and tool calls. A later step of an agent shows only what it read that the step before had not.
- A job nobody tested shows its label instead (`UntestedJob.tsx`). Its button sends calls to another company, so the text above it must always say what is sent and to whom.
- "Compare models" (`CompareModels.tsx`) follows the same rule, and also says the cost. It asks the server every 2 seconds while a comparison runs. `MonthlyCost.tsx` compares today's model, the cheaper one and a GPU; a cost worked out from a list price says "about".
- The setup prompt and code on the Connect page are in `sendExamples.ts`. Run the code samples after changing them: people paste them into their own apps.
- The Google button shows only when the server has `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.
- `null` in a measurement shows as "not measured", never as zero.
- Run them with `npx next dev -H localhost`: without `-H`, everyone on the same Wi-Fi can open the login page.
