# Notes: mobile-engineer (Diego Hernández)

Fetched 2026-12-02.

1. For a new React Native app, the official docs recommend using a framework rather than bare React Native, so you write your app instead of building navigation and native-module plumbing yourself. [source](https://reactnative.dev/docs/environment-setup)
2. The framework they name is Expo. It provides file-based routing, universal libraries, a standard set of native modules, and plugins that change native code without managing native files. [source](https://reactnative.dev/docs/environment-setup)
3. Flutter iOS builds run through Xcode (simulator or physical device). The setup has you install the latest Xcode, accept its licenses, and download the iOS platform and simulator runtimes. [source](https://docs.flutter.dev/platform-integration/ios/setup)
4. Flutter plugins that use native iOS code need CocoaPods. [source](https://docs.flutter.dev/platform-integration/ios/setup)
5. To run a Flutter app on an iPhone, even for testing, you connect it to your Mac and set up trust between them. Every iOS build path assumes a Mac. [source](https://docs.flutter.dev/platform-integration/ios/setup)
6. Jetpack Compose works alongside Views in both directions (Compose inside Views, and Views inside Compose), so you don't have to migrate an XML app all at once. [source](https://developer.android.com/develop/ui/compose/migrate)
7. Solo-dev takeaway from the point above: write new screens in Compose and convert old ones only when you touch them. A full rewrite is optional. [source](https://developer.android.com/develop/ui/compose/migrate)
8. Firebase Spark (no-cost) plan, Cloud Firestore: 1 GiB stored, 10 GiB/month network egress, 50K document reads/day, 20K writes/day, 20K deletes/day. [source](https://firebase.google.com/pricing)
9. Firebase Authentication is free up to 50K monthly active users on Spark (50 for SAML/OIDC providers). [source](https://firebase.google.com/pricing)
10. Firebase Cloud Messaging (push notifications) has no cost. [source](https://firebase.google.com/pricing)
11. Cloud Functions are not available on Spark. Using them means moving to the Blaze (pay-as-you-go) plan. [source](https://firebase.google.com/pricing)
12. Firestore bills per document read, write and delete. Takeaway: a bill that jumps usually means too many reads: listeners on large collections, or no pagination or caching. Check reads/day against the limits above. [source](https://firebase.google.com/pricing)
13. Platform-risk case study: Reddit's API pricing (about $12,000 per 50 million calls) would have cost Apollo about $20 million a year at 7 billion requests a month. Avoid building your whole app on one third-party API you don't control. [source](https://www.theverge.com/2023/5/31/23743993/reddit-apollo-client-api-cost)
