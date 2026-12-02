# 6. Case studies: solo mobile-app developers

Short, sourced notes to drop into the experts' knowledge folders. "Lesson" means what the developer says they learned or would do differently; it is not our opinion.

## David Smith: Widgetsmith (iOS)
- **Built:** A home-screen widget customizer, adapted from his earlier Watchsmith app when iOS 14 added widgets. Released Sept 16, 2020, the day iOS 14 shipped. It was his **59th** app after 12 years as an indie developer.
- **Marketing:** No paid campaign. A creator's TikTok walkthrough on "aesthetic" home screens went viral. Widgetsmith hit **#1 on the App Store** and stayed there for a couple of weeks.
- **Lesson:** Keep shipping. "I've launched more failures probably than anyone"; a few steady earners (e.g. Audiobooks, Pedometer++) paid for the experiments. Be ready on day one of a new Apple platform feature.
- **Experts:** `aso_marketing`, `product_strategist`, `ios_engineer`
- Sources: [Widgetsmith Five Years Later (david-smith.org)](https://www.david-smith.org/blog/2025/09/18/widgetsmith-at-five/), [Sub Club podcast: Lessons from 50M downloads](https://subclub.com/episode/lessons-learned-from-50-million-downloads-david-smith-widgetsmith)

## Marco Arment: Overcast (iOS podcast player)
- **Built:** A podcast app with audio features (Smart Speed, Voice Boost), developed and run by one person.
- **Marketing / model:** Launched in 2014 as free with limits plus a $5 unlock. With Overcast 2.0 (2015) he switched to **everything free + optional patronage**, and later added ads and subscriptions.
- **Lesson:** He calls one of his biggest Instapaper mistakes putting short-term paid-app revenue ahead of long-term growth while a VC-funded competitor went free. So he removed barriers early in a market that free apps were entering.
- **Experts:** `monetization`, `product_strategist`
- Source: [Pragmatic app pricing (marco.org)](https://marco.org/2015/10/13/pragmatic-pricing)

## Christian Selig: Apollo for Reddit (iOS)
- **Built:** A very popular third-party Reddit client, sold through subscriptions (Apollo Ultra $1.49/mo or $12.99/yr).
- **Marketing:** Grew inside the Reddit community itself (r/apolloapp), with constant engagement with users.
- **What happened:** Reddit's 2023 API pricing would have cost about **$20M/year** (7B requests/month). The average user cost $2.50/mo in API fees, more than the subscription price. The app shut down on June 30, 2023.
- **Lesson:** Platform risk. When your whole product depends on someone else's API, a pricing change can wipe it out. Model your per-user costs against revenue and have a plan B.
- **Experts:** `backend_engineer`, `monetization`, `product_strategist`
- Sources: [The Verge: $20M a year](https://www.theverge.com/2023/5/31/23743993/reddit-apollo-client-api-cost), [The Verge: Selig interview](https://www.theverge.com/2023/6/13/23759180/reddit-protest-private-apollo-christian-selig-subreddit), [Selig's announcement (r/apolloapp)](https://www.reddit.com/r/apolloapp/comments/144f6xm/apollo_will_close_down_on_june_30th_reddits/)

## Jordi Bruin: Good Snooze (Navi, Posture Pal, MacWhisper)
- **Built:** 20+ small, focused Apple apps. Examples: Posture Pal uses AirPods motion sensors to detect slouching, and Navi translates conversations live.
- **Method:** The **"2-2-2 Method"**: 2 hours to prototype and test feasibility, 2 days to build a version for friends, 2 weeks to ship.
- **Lesson:** Make utilities that solve one specific problem in the simplest way. Don't try to perfect a big app up front. Ship a few core features, check traction, then decide whether to invest more. Build quickly around new Apple technologies.
- **Experts:** `product_strategist`, `ios_engineer`, `ux_designer`
- Source: [Apple Developer: Jordi Bruin on simplicity and the 2-2-2 Method](https://developer.apple.com/news/?id=77glyihi)

## Patterns across all four
1. Many small bets beat one big bet (Smith, Bruin).
2. Distribution often comes from community and creators, not ads (Smith, Selig).
3. Pricing is a strategic choice, not a detail (Arment, Selig).
4. Know your dependency risk and per-user cost (Selig).
