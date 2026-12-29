# shopify-scripttag-check

On March 1, 2027 Shopify stops injecting script tags into online store pages. Whatever a store still loads that way stops running that day: review widgets, chat bubbles, tracking, upsell pop-ups.

This script answers two questions:

- **Store owners:** which script tags does my store load right now?
- **App developers:** where does my app still create or update script tags?

One Python file, no dependencies, Python 3.8 or newer.

On December 24, 2026 I ran it against the home pages of five well-known Shopify stores in North America. All five still load script tags, between 2 and 7 each.

No Python at hand? The same check runs in the browser on Apify: [Shopify Script Tag Checker](https://apify.com/dmitruns/shopify-script-tag-checker).

## Check a store

```
$ python scripttag_check.py store https://your-store.com

https://your-store.com: 2 script tag(s). Shopify stops loading these on 2027-03-01.

   1. cdn.reviews-app.example
      https://cdn.reviews-app.example/loader.js?shop=demo-store.myshopify.com
   2. widgets.chat-app.example
      https://widgets.chat-app.example/w.js?id=42&shop=demo-store.myshopify.com

Each line is an app (or a leftover from a removed app) that injects code into your store.
Ask the app's developer whether they have moved to an app embed block or a web pixel.
Source: https://shopify.dev/changelog/online-store-script-tags-deprecation
```

The output above comes from `example/storefront.html` in this repo, with made-up app names.

It reads the public page, the same HTML a visitor's browser gets, and pulls the list from the loader Shopify adds to every storefront for script tags. No login, no API key, nothing is installed in the store. A password-protected store can't be checked this way: the scanner recognizes its password page, says so and exits with code 2 instead of reporting the store clean.

A host you don't recognize is often an app you uninstalled whose script tag stayed behind. Those stop on March 1 too, which is fine, but check the list before assuming everything on it still matters.

## Check an app's code

```
$ python scripttag_check.py code ./my-shopify-app

web/install.js:4  GraphQL scriptTagCreate (returns a user error since 2026-10-01)
    scriptTagCreate(input: { src: "https://cdn.reviews-app.example/loader.js", displayScope: ONLINE_STORE }) {
web/legacy.rb:2  REST ScriptTag resource (POST/PUT rejected since 2026-10-01)
    response = client.post("/admin/api/2024-01/script_tags.json", script_tag: { event: "onload", src: SRC })

2 line(s). Script tags stop loading on 2027-03-01; replace them with an app embed block
in a theme app extension, or a web pixel for analytics. Source: https://shopify.dev/changelog/online-store-script-tags-deprecation
```

It looks for `scriptTagCreate`, `scriptTagUpdate`, the REST `script_tags.json` resource, `ScriptTag` classes and `display_scope`, in JavaScript, TypeScript, Ruby, Python, PHP, Go, GraphQL, Liquid and config files. `node_modules`, `vendor` and build folders are skipped.

Both modes take `--json`. Exit code is 1 when anything is found, 0 when clean, 2 when the check couldn't run (an error, a page that isn't a Shopify storefront, a password-protected store), so the code check can run in CI.

## What Shopify changed

From [Shopify's changelog](https://shopify.dev/changelog/online-store-script-tags-deprecation) (posted August 24, 2026):

| Date | What happens |
|---|---|
| October 1, 2026 | `scriptTagCreate` and `scriptTagUpdate` return a user error; the REST `ScriptTag` resource rejects `POST` and `PUT`. Existing script tags keep running. |
| March 1, 2027 | Shopify stops injecting script tags into storefronts. |

The `scriptTags` query and `scriptTagDelete` keep working. The change covers script tags with `display_scope` `online_store`.

The replacement Shopify names is an app embed block shipped in a theme app extension. If the script only sends analytics, a web pixel is the replacement, and it needs no action from the merchant.

## Tests

```
python -m unittest -v test_scripttag_check
```

## Need it done before March 1?

If you run an app that still injects a script tag, I can move it to an app embed block for a fixed price: theme app extension built, tested on a development store, ready for you to release before March 1. If you own a store and an app on your list hasn't moved, I can check it and tell you what to replace it with. Open an issue titled "Migration help" with the output, and I'll reply with a price and a date.

Fixed prices, the $49 audit and how ordering works are on one page: https://crewzo.dev/scripttags/ If you would rather do it yourself, the step-by-step guide is at https://crewzo.dev/scripttags/guide/

## License

MIT
