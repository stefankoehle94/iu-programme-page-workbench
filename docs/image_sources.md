# Free image sources: limits and commercial-use terms

Status: research note (Phase A, 2026-12-03), checked on the providers' own pages that day.
Limits change; re-check before a paid or high-volume run. Not legal advice: the use on an IU
page needs IU's legal check. **Built (Phase B, 2026-12-03, the user: "Yes, this order"):** IU's
own pictures → Pexels → Cloudflare FLUX.1 [schnell] (`pipeline/images/stock.py`, config
`config/images.yaml` `fallbacks`). Each needs a key the user creates, set as environment
variables: `PEXELS_API_KEY` (free at https://www.pexels.com/api/), and `CLOUDFLARE_ACCOUNT_ID` +
`CLOUDFLARE_API_TOKEN` (a Workers AI token). Without a key the step is logged "not run: no key"
and makes no call. FLUX is capped at 200 pictures a day (`max_per_day`).

| Option | Free limit | Commercial use | Attribution | Restrictions that matter for us | Source |
|---|---|---|---|---|---|
| **Pexels** (photos, API) | API: 200 requests/hour, 20,000/month per key (higher limits free on request; one help page says increases are paused) | Yes: websites, ads, print | Not required (appreciated) | No unflattering use of identifiable people; no implied endorsement by people or brands shown; don't resell unaltered copies; no use in trademarks | https://www.pexels.com/license/ · https://help.pexels.com/hc/en-us/articles/900006470063 |
| **Unsplash** (photos, API) | API demo: 50 requests/hour; production (free, after approval): 5,000/hour; image file loads don't count | Yes | License: not required. API guidelines: credit photographer + Unsplash, hotlink the returned URLs | No selling without significant change; no compiling a competing service; API apps must hotlink and attribute | https://unsplash.com/license · https://unsplash.com/documentation |
| **Cloudflare Workers AI** (text-to-image, e.g. `@cf/black-forest-labs/flux-1-schnell`) | 10,000 Neurons/day, also on the Workers Free plan; then $0.011 per 1,000 Neurons (Workers Paid). flux-1-schnell: 4.80 Neurons per 512×512 tile + 9.60 per step → 4.80 + 4 × 9.60 = 43.2 Neurons per 512×512 image at 4 steps, about 230 images/day *(our arithmetic)* | Cloudflare defers to the model's license; FLUX.1 [schnell] is Apache 2.0 (commercial use allowed) | None required by Apache 2.0 for outputs | Output is "Customer Content"; Cloudflare doesn't train on it. Pictures must be labelled "KI-generiert" (our rule) and never show a real person or place as IU's | https://developers.cloudflare.com/workers-ai/platform/pricing/ · https://developers.cloudflare.com/workers-ai/platform/privacy/ · https://huggingface.co/black-forest-labs/FLUX.1-schnell |
| **Hugging Face Inference Providers** | Free account: $0.10 credits/month, no pay-as-you-go (blocked when used up); PRO ($9/month): $2.00 credits/month + pay-as-you-go | Depends on each model's license: FLUX.1 [schnell] Apache 2.0 = yes; FLUX.1 [dev] = non-commercial license, so **no** | Per model license | Check the license on every model card before use; $0.10 is only a few images, so effectively a test tier | https://huggingface.co/docs/inference-providers/pricing |

## Recommendation (for the user to decide)
1. **Keep IU's own pictures first** (current rule), then **Pexels** for stock photos: commercial
   use, no attribution, a generous free API. Unsplash works too but requires hotlinking and
   credits in an API app, which our static pages would have to show.
2. For generated pictures, **Cloudflare Workers AI with FLUX.1 [schnell]** is the only free option
   with a daily allowance large enough for 5 programmes; Hugging Face's free tier is too small.
3. Whatever the source, keep today's rules: the "KI-generiert" label, no picture implying a
   profession the facts don't grant (`config/images.yaml` licensed_professions), no identifiable
   person presented as an IU student.
