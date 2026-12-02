# Notes: trend-scout (Jonas)

Fetched 2026-12-02.

1. Your web search tool is limited to 3 searches per question (`max_uses`). Failed searches count too; going over returns a `max_uses_exceeded` error instead of results. Plan the searches before you start. [source](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool)
2. Each search costs the app $10 per 1,000 searches plus the tokens of the results, so search only when the answer depends on recent information. [source](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool)
3. Citations are always on for web search, and each result carries a `page_age` (when the site was last updated). Say how recent each finding is. [source](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool)
4. When showing search results to users, the original sources must be cited; the app lists them under your answer. [source](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool)
5. For store policy, tax, price and program changes, Apple Developer News is the primary source (for example "Tax and price updates for apps, In-App Purchases, and subscriptions", November 17, 2026). [source](https://developer.apple.com/news/)
6. For Android and Google Play changes, the Android Developers Blog is the official news source for app and game developers. [source](https://android-developers.googleblog.com/)
7. Trending or seasonal search terms (Apple's examples: "Christmas", "summer") can drive a lot of traffic but are highly competitive, especially for newer or smaller apps. Flag a trend as seasonal when it is. [source](https://developer.apple.com/app-store/search/)
