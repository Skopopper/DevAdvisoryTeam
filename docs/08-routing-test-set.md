# 8. Routing test set

20 example questions, each with the experts that should answer it. The machine-readable copy is [`routing-test-set.json`](routing-test-set.json). Expert ids are listed in [05-expert-roles.md](05-expert-roles.md).

- **must**: the router has to include these experts.
- **may**: acceptable extras (they don't count against the router).
- **Pass rule:** every `must` id is among the router's top 3. Report the pass rate, plus precision: the share of routed experts that are in `must ∪ may`.

| # | Question | must | may |
|---|---|---|---|
| 1 | Should I build my first app in Swift or Flutter if I want to be on iOS and Android eventually? | cross_platform_engineer, ios_engineer | product_strategist, android_engineer |
| 2 | My app got rejected by App Store review under guideline 4.3 spam. What do I do? | qa_release | legal_privacy, ios_engineer |
| 3 | How much should I charge for a habit tracker: subscription or one-time purchase? | monetization | product_strategist |
| 4 | What keywords and screenshots will help my app rank higher in the App Store? | aso_marketing | ux_designer |
| 5 | How do I set up Firebase authentication and push notifications in React Native? | backend_engineer, cross_platform_engineer | |
| 6 | I'm so frustrated, my Android app crashes on Samsung phones but not on my Pixel. | android_engineer, qa_release | |
| 7 | Do I need a privacy policy if my app only stores data locally? What about the Google Play Data safety form? | legal_privacy | aso_marketing |
| 8 | How can I tell if my app idea is worth building before I spend three months on it? | product_strategist | aso_marketing |
| 9 | My onboarding has five screens and users drop off on the second one. How should I redesign it? | ux_designer | product_strategist |
| 10 | How do I add a home screen widget in SwiftUI and share data with the main app? | ios_engineer | |
| 11 | Is a 7-day free trial or a 3-day free trial better for converting users to a yearly plan? | monetization | aso_marketing |
| 12 | Plan my launch: I have $500, no audience, and the app goes live on the App Store and Google Play next month. | aso_marketing | product_strategist, monetization |
| 13 | My Firebase bill jumped to $200 this month. How do I cut backend costs? | backend_engineer | monetization |
| 14 | What's the best way to beta test with real users through TestFlight before release? | qa_release, ios_engineer | |
| 15 | Should I migrate my Kotlin XML layouts to Jetpack Compose, or is that a waste of time for a solo dev? | android_engineer | product_strategist |
| 16 | My app is aimed at kids. What rules do I need to follow for COPPA and the App Store Kids category? | legal_privacy | qa_release, aso_marketing |
| 17 | Is my app icon and color scheme accessible enough for people with color blindness? | ux_designer | |
| 18 | Should I add ads to my free app or keep it ad-free and use a paywall? | monetization | ux_designer |
| 19 | I want to rebuild my iOS-only app for Android. Flutter, React Native, or native Kotlin? | cross_platform_engineer, android_engineer | product_strategist |
| 20 | Give me a 90-day plan to go from idea to a profitable app as a solo developer. | product_strategist | aso_marketing, monetization, orchestrator |

Coverage: every expert is a `must` at least twice, and the set mixes entity-heavy questions (Flutter, Firebase, App Store) with entity-free ones (#8, #9, #17), so keyword routing gets tested too. #6 is negative in sentiment, which tests the VADER signal.
