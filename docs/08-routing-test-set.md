# 8. Routing test set

50 example questions, each with the stage advisors that should answer it. The machine-readable copy is [`routing-test-set.json`](routing-test-set.json). Advisor ids are listed in [expert-roster.md](expert-roster.md).

- **must**: the router has to include these advisors.
- **may**: acceptable extras (they don't count against the router).
- **Pass rule:** every `must` id is among the router's top 3. Report the pass rate, plus precision: the share of routed advisors that are in `must ∪ may`.
- The eight stage advisors are routable, and so is the Chief of Staff (`orchestrator`), alone, for planning questions and when nothing scores. Since v2 the trend scout (`trend-scout`, Jonas) is routed when a question says "meme" or "trending" (not "viral", which stays with growth-advisor).

| # | Question | must | may |
|---|---|---|---|
| 1 | Should I build my first app in Swift or Flutter if I want to be on iOS and Android eventually? | build-lead | product-designer |
| 2 | My app got rejected by App Store review under guideline 4.3 spam. What do I do? | release-compliance | build-lead, growth-advisor |
| 3 | How much should I charge for a habit tracker: subscription or one-time purchase? | revenue-advisor | idea-validation |
| 4 | What keywords and screenshots will help my app rank higher in the App Store? | growth-advisor | product-designer |
| 5 | How do I set up Firebase authentication and push notifications in React Native? | build-lead | retention-support |
| 6 | I'm so frustrated, my Android app crashes on Samsung phones but not on my Pixel. | build-lead, release-compliance |  |
| 7 | Do I need a privacy policy if my app only stores data locally? What about the Google Play Data safety form? | release-compliance | growth-advisor, business-ops |
| 8 | How can I tell if my app idea is worth building before I spend three months on it? | idea-validation |  |
| 9 | My onboarding has five screens and users drop off on the second one. How should I redesign it? | product-designer | retention-support |
| 10 | How do I add a home screen widget in SwiftUI and share data with the main app? | build-lead |  |
| 11 | Is a 7-day free trial or a 3-day free trial better for converting users to a yearly plan? | revenue-advisor |  |
| 12 | Plan my launch: I have $500, no audience, and the app goes live on the App Store and Google Play next month. | growth-advisor | revenue-advisor, release-compliance |
| 13 | My Firebase bill jumped to $200 this month. How do I cut backend costs? | build-lead | revenue-advisor |
| 14 | What's the best way to beta test with real users through TestFlight before release? | release-compliance | build-lead |
| 15 | Should I migrate my Kotlin XML layouts to Jetpack Compose, or is that a waste of time for a solo dev? | build-lead | product-designer |
| 16 | My app is aimed at kids. What rules do I need to follow for COPPA and the App Store Kids category? | release-compliance | growth-advisor |
| 17 | Is my app icon and color scheme accessible enough for people with color blindness? | product-designer |  |
| 18 | Should I add ads to my free app or keep it ad-free and use a paywall? | revenue-advisor |  |
| 19 | I want to rebuild my iOS-only app for Android. Flutter, React Native, or native Kotlin? | build-lead |  |
| 20 | Give me a 90-day plan to go from idea to a profitable app as a solo founder. | idea-validation | revenue-advisor, growth-advisor |
| 21 | Who are my competitors for a meal-planning app, and is there real demand in that market? | idea-validation | growth-advisor |
| 22 | What should the MVP scope be for a dog-walking marketplace? I want the smallest version that tests the idea. | idea-validation | product-designer |
| 23 | Can you turn my idea into a list of screens and a simple user flow I can paste into Lovable? | product-designer | build-lead, idea-validation |
| 24 | I don't code. Should I use Cursor, Lovable or Replit to build my app, and what should my first prompt say? | build-lead |  |
| 25 | The AI built my login screen but I can't tell if it actually works. How do I check the code without being a programmer? | build-lead | release-compliance |
| 26 | What should I test before I submit my vibe-coded app, and how do I find beta testers? | release-compliance | build-lead |
| 27 | How do I get my first 1,000 downloads with TikTok and Instagram videos? | growth-advisor |  |
| 28 | Write me a tagline and a store description that converts for my budgeting app. | growth-advisor | revenue-advisor |
| 29 | Should I use AdMob or AppLovin MAX mediation with Unity Ads for rewarded videos, and what eCPM and fill rate can I expect? | revenue-advisor |  |
| 30 | How much ad revenue will I lose on iOS if most users decline App Tracking Transparency, and should I add banner or interstitial ads instead? | revenue-advisor | release-compliance |
| 31 | Should I use RevenueCat or Stripe for subscriptions, and which analytics metrics should I track for conversion? | revenue-advisor | build-lead |
| 32 | Users download my app but most never come back after day one. How do I improve retention? | retention-support | product-designer, growth-advisor |
| 33 | I'm getting one-star ratings and angry reviews. How should I reply and handle support on my own? | retention-support | release-compliance |
| 34 | Do I need an LLC before I publish on the App Store, and how do Apple payouts and taxes work? | business-ops | release-compliance, revenue-advisor |
| 35 | I'm hiring a freelancer to fix my app. What should the contract say so I own the code? | business-ops | build-lead |
| 36 | Do I need a D-U-N-S number and an EIN to enroll in the Apple Developer Program as a company? | business-ops | release-compliance |
| 37 | How often should I send push notification reminders so inactive users come back without annoying them? | retention-support | build-lead |
| 38 | Where do I start? I have an idea for a dog-walking app but no plan yet. | orchestrator |  |
| 39 | I validated my idea and finished the designs. What's next? | orchestrator |  |
| 40 | What should I do first: build the app or set up an LLC? | orchestrator |  |
| 41 | What are my next steps this week? | orchestrator |  |
| 42 | Am I on track to launch by March? What milestone should I hit first? | orchestrator |  |
| 43 | I'm overwhelmed. What do I do first? | orchestrator |  |
| 44 | Where do I start with TikTok and Instagram marketing for my launch? | growth-advisor |  |
| 45 | My app got rejected under guideline 4.3 spam. What are my next steps? | release-compliance |  |
| 46 | What memes are everyone sharing this week? | trend-scout |  |
| 47 | What's trending on TikTok right now? | trend-scout | growth-advisor |
| 48 | Is there a meme I could use to promote my app launch? | trend-scout, growth-advisor |  |
| 49 | Which apps are trending in the App Store this month? | trend-scout | growth-advisor, release-compliance |
| 50 | My launch video went viral on TikTok. How do I keep the momentum? | growth-advisor | retention-support |

Coverage: every stage advisor is a `must` at least twice (idea-validation 4, product-designer 3, build-lead 9, release-compliance 6, growth-advisor 4, revenue-advisor 6, retention-support 3, business-ops 3). Questions #1–20 are the original set, re-labelled for the eight stages (pricing and ads moved from growth-advisor to revenue-advisor; idea questions moved from product-designer to idea-validation). #21–37 add non-coder phrasing ("I don't code", "without being a programmer"), AI build tools (Cursor, Lovable, Replit), ad revenue (#29 AdMob/AppLovin MAX/Unity Ads mediation, eCPM and fill rate; #30 App Tracking Transparency and banner vs interstitial), retention and reviews, and the business side (LLC, payouts, taxes, freelancer contracts, D-U-N-S). #38–43 are planning questions that must go to Amara alone ("where do I start", "what's next", "what first", "next steps", "am I on track"); #44–45 use the same phrases but are clearly about one stage, so they stay with that advisor. #6 still needs two advisors and is negative in sentiment, which tests the VADER signal. #46–50 (v2) cover Jonas: "meme" and "trending" route to him, alongside Leila when the question is also about marketing; #50 checks that "viral" stays with Leila.

Current result: **50/50 pass** (original #1–45: 45/45; trend-scout additions #46–50: 5/5), **98% precision** (55 of 56 routed advisors expected). Run `python scripts/run_routing_tests.py`.
