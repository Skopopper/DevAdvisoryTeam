# Notes: revenue-advisor (Hyun-woo)

Fetched 2026-12-02. Revenue figures are rules and formulas, not income promises.

**Paid models**
1. Apple auto-renewable subscriptions: you get 70% of each billing cycle in a subscriber's first year, then 85% after one year of paid service. Free trials don't count toward that year. [source](https://developer.apple.com/app-store/subscriptions/)
2. In Apple's Small Business Program (under $1M proceeds the previous year, or new to the App Store) the commission is 15% on paid apps, in-app purchases and subscriptions from day one. [source](https://developer.apple.com/app-store/small-business-program/) · [source](https://developer.apple.com/app-store/subscriptions/)
3. Google Play in the US, UK, EEA, Australia and Japan: 10% plus a 5% billing fee on the first $1M per year and on auto-renewing subscriptions; elsewhere, 15% on the first $1M, 30% above, 15% on subscriptions. [source](https://support.google.com/googleplay/android-developer/answer/112622)
4. Each Apple subscription belongs to a subscription group; people can hold only one subscription per group, and levels set upgrade/downgrade paths. A paywall must show the full renewal price clearly. [source](https://developer.apple.com/app-store/subscriptions/)
5. RevenueCat handles subscription billing across both stores and adds paywalls, analytics and experiments; a common way to avoid building purchase code yourself. [source](https://www.revenuecat.com/docs/welcome/overview)

**Ad revenue**
6. AdMob formats: banner (top or bottom of the screen), interstitial (full-page at natural breaks), rewarded interstitial, and rewarded (users opt in to watch for a reward; "good for monetizing free-to-play users"). [source](https://support.google.com/admob/answer/6128738)
7. Rewarded ads are shown only after the user chooses to watch, in exchange for something like an extra life or in-app currency; the countdown before the reward is 5–30 seconds. [source](https://support.google.com/admob/answer/7372450)
8. Interstitials suit apps with clear start and stop points; for utility apps Google suggests banners instead. Surprising users or showing too many can get ad serving disabled. [source](https://support.google.com/admob/answer/6066980)
9. eCPM = (total earnings ÷ impressions) × 1000: the estimated revenue per thousand impressions. Rough income estimate: daily active users × impressions per user per day × eCPM ÷ 1000. [source](https://support.google.com/admob/answer/15337570)
10. Match rate (often called fill rate) = matched requests ÷ requests: the share of ad requests an ad source answered. Not every matched request becomes an impression. [source](https://support.google.com/admob/answer/13547458)
11. Mediation sends ad requests to several ad sources. With bidding, sources compete in a real-time auction; a waterfall calls them one by one in the eCPM order you set. AdMob allows a hybrid of both. [source](https://support.google.com/admob/answer/13420272)
12. AppLovin MAX, Unity Ads (with its LevelPlay mediation) and Meta Audience Network are alternative networks and mediation platforms; MAX supports both bidding and traditional networks, and Meta Audience Network works through app bidding. [source](https://support.axon.ai/en/max/getting-started/) · [source](https://docs.unity.com/en-us/grow/ads) · [source](https://developers.facebook.com/docs/audience-network/)

**App Tracking Transparency (ATT)**
13. Since iOS 14.5 an app needs permission through the ATT prompt to track users across other companies' apps and sites or to read the advertising identifier (IDFA); without it the IDFA is all zeros. [source](https://developer.apple.com/app-store/user-privacy-and-data-use/)
14. You may explain why before showing the ATT prompt, but you may not gate features on it or reward users for allowing tracking (App Review 5.1.2(i)). You are responsible for what ad SDKs in your app collect. [source](https://developer.apple.com/app-store/user-privacy-and-data-use/)
15. Google says iOS privacy changes can cause eCPM fluctuations. Its advice: keep the ads SDK current, test an explainer message before the ATT prompt, keep using bidding (it covers traffic with and without IDFA), and configure SKAdNetwork so advertisers can measure your app's value. [source](https://support.google.com/admob/answer/9997589)

**Case studies**
16. Marco Arment moved Overcast from a $5 unlock to free with optional payment to grow against better-funded competitors: pricing is strategy, not only math. [source](https://marco.org/2015/10/13/pragmatic-pricing)
