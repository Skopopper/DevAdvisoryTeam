# 8. Routing test set

20 example questions, each with the experts that should answer it. The machine-readable copy is [`routing-test-set.json`](routing-test-set.json). Advisor ids are listed in [expert-roster.md](expert-roster.md) (the ten original roles were merged into four advisors; the mapping is there too).

- **must**: the router has to include these experts.
- **may**: acceptable extras (they don't count against the router).
- **Pass rule:** every `must` id is among the router's top 3. Report the pass rate, plus precision: the share of routed experts that are in `must ∪ may`.

| # | Question | must | may |
|---|---|---|---|
| 1 | Should I build my first app in Swift or Flutter if I want to be on iOS and Android eventually? | mobile-engineer | product-designer |
| 2 | My app got rejected by App Store review under guideline 4.3 spam. What do I do? | release-compliance | mobile-engineer |
| 3 | How much should I charge for a habit tracker: subscription or one-time purchase? | growth-advisor | product-designer |
| 4 | What keywords and screenshots will help my app rank higher in the App Store? | growth-advisor | product-designer |
| 5 | How do I set up Firebase authentication and push notifications in React Native? | mobile-engineer |  |
| 6 | I'm so frustrated, my Android app crashes on Samsung phones but not on my Pixel. | mobile-engineer, release-compliance |  |
| 7 | Do I need a privacy policy if my app only stores data locally? What about the Google Play Data safety form? | release-compliance | growth-advisor |
| 8 | How can I tell if my app idea is worth building before I spend three months on it? | product-designer | growth-advisor |
| 9 | My onboarding has five screens and users drop off on the second one. How should I redesign it? | product-designer |  |
| 10 | How do I add a home screen widget in SwiftUI and share data with the main app? | mobile-engineer |  |
| 11 | Is a 7-day free trial or a 3-day free trial better for converting users to a yearly plan? | growth-advisor |  |
| 12 | Plan my launch: I have $500, no audience, and the app goes live on the App Store and Google Play next month. | growth-advisor | product-designer |
| 13 | My Firebase bill jumped to $200 this month. How do I cut backend costs? | mobile-engineer | growth-advisor |
| 14 | What's the best way to beta test with real users through TestFlight before release? | release-compliance, mobile-engineer |  |
| 15 | Should I migrate my Kotlin XML layouts to Jetpack Compose, or is that a waste of time for a solo dev? | mobile-engineer | product-designer |
| 16 | My app is aimed at kids. What rules do I need to follow for COPPA and the App Store Kids category? | release-compliance | growth-advisor |
| 17 | Is my app icon and color scheme accessible enough for people with color blindness? | product-designer |  |
| 18 | Should I add ads to my free app or keep it ad-free and use a paywall? | growth-advisor | product-designer |
| 19 | I want to rebuild my iOS-only app for Android. Flutter, React Native, or native Kotlin? | mobile-engineer | product-designer |
| 20 | Give me a 90-day plan to go from idea to a profitable app as a solo developer. | product-designer | growth-advisor |

Coverage: every advisor is a `must` several times (mobile-engineer 8, release-compliance 5, growth-advisor 5, product-designer 4). The set mixes entity-heavy questions (Flutter, Firebase, App Store) with entity-free ones (#8, #9, #17), so keyword routing gets tested too. #6 and #14 each need two advisors (mobile-engineer and release-compliance). #6 is also negative in sentiment, which tests the VADER signal. After the merge, questions that used to need two engineers (#1, #5, #19) need only mobile-engineer.
