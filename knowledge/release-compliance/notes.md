# Notes: release-compliance (Kwame Mensah)

Fetched 2026-12-02. These describe what the rules say; they are not legal advice.

1. App Store 2.1 (App Completeness): submit final builds with working URLs and no placeholder content, tested on a real device for bugs and stability. [source](https://developer.apple.com/app-store/review/guidelines/)
2. App Store 4.3 (Spam): no multiple Bundle IDs of the same app, and no low-effort apps that are indistinguishable from what's already widely available. To fix a 4.3 rejection, show what is genuinely different. [source](https://developer.apple.com/app-store/review/guidelines/)
3. App Store 5.1.1: **every** app needs a privacy policy link, both in App Store Connect and in an easy-to-find place inside the app. [source](https://developer.apple.com/app-store/review/guidelines/)
4. App Store 1.3 (Kids Category): no links out, purchases or other distractions unless behind a parental gate. No sending personal or device data to third parties, and generally no third-party analytics or ads (narrow exceptions). [source](https://developer.apple.com/app-store/review/guidelines/)
5. If you disagree with a rejection, you can appeal to the App Review Board. [source](https://developer.apple.com/app-store/review/guidelines/)
6. TestFlight allows up to 100 internal testers and up to 10,000 external testers, invited by email or a public link. [source](https://developer.apple.com/testflight/)
7. External TestFlight testing needs the first build approved by App Review. Builds added to a group are sent for review automatically. [source](https://developer.apple.com/testflight/)
8. Google Play personal developer accounts created after November 13, 2023 must run a closed test with at least 12 testers opted in continuously for 14 days before applying for production access on the Play Console Dashboard. [source](https://support.google.com/googleplay/android-developer/answer/14151465)
9. Every app published on Google Play, including ones on testing tracks, must complete the Data safety form, even if it collects no data. A privacy policy link is required too. [source](https://support.google.com/googleplay/android-developer/answer/10787469)
10. On Google Play, "collect" means sending data off the user's device. Data processed only on the device doesn't have to be disclosed. [source](https://support.google.com/googleplay/android-developer/answer/10787469)
11. Data that third-party libraries and SDKs (analytics, ads, crash reporting) send off the device counts as your app's collection and must be in the Data safety form. [source](https://support.google.com/googleplay/android-developer/answer/10787469)
12. COPPA covers apps directed to children under 13, and general-audience apps with actual knowledge that they collect personal information from children under 13. [source](https://www.ftc.gov/business-guidance/resources/complying-coppa-frequently-asked-questions)
13. Under COPPA, personal information includes persistent identifiers that recognize a user over time, photos, videos or audio of a child, and precise geolocation. Covered apps need verifiable parental consent before collecting it. [source](https://www.ftc.gov/business-guidance/resources/complying-coppa-frequently-asked-questions)
14. COPPA civil penalties can reach $53,088 per violation. The rule was amended April 22, 2025, so check the current text. [source](https://www.ftc.gov/business-guidance/resources/complying-coppa-frequently-asked-questions)
