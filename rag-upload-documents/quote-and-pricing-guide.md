# Demo quotes and pricing: FAQ

> DEMO ONLY. Quotes and rates are invented test values. They are not offers of insurance, real premiums, or financial advice.

## What inputs are used for a demo quote?

The demo quote uses:

1. The selected active demo plan
2. The applicant's age band
3. Coverage type
4. Region

The demo does not ask health questions or use health history.

## How is the illustrative amount calculated?

The Quote service uses this deterministic formula:

`illustrative premium = plan base rate × age factor × coverage factor × region factor`

The service returns the calculated amount and a breakdown of the factors. The exact factors are editable by the demo administrator and may change. The Quote service is authoritative for the displayed demo calculation; the assistant should explain the retrieved breakdown, not calculate or alter a premium itself.

## Is a plan's base monthly rate the same as my quote?

Not necessarily. The base monthly rate is a starting demo value. The quote may be adjusted by the age-band, coverage and region factors.

## How long is a quote valid?

A demo quote is valid for 30 days. An expired quote cannot be used to submit an application; request a new illustrative quote.

## Are these actual prices?

No. All values are invented test data for a software demonstration. They are not an offer, a binding rate, or real insurance pricing.
