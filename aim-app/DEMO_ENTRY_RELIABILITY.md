# Coach demo entry and help

The public landing previously waited on an unauthenticated backend stats request
to render fictional sample data. A cold/unreachable service could delay entry,
and the hero/feature buttons had no destinations. The page now reads its explicit
illustration locally, links upload/account CTAs to real routes, and uses anchors
for example/about sections. It does not contact the film backend to render.

Unmeasured service metrics and unsupported automatic-player-ID/live-stat claims
were replaced with descriptions of existing film, shooting, clip and team flows.
The conceptual example explicitly labels fictional data and unsupported sample
metrics; it is not an accuracy or readiness claim. This does not implement or
remove future feature requirements.

Dashboard Get help now opens `/dashboard/help`, replacing a hardcoded mailbox
whose ownership/delivery was not established. The guide explains upload session
limits, processing/playback recovery, optional review, missing stats and private
issue reporting. It does not submit tickets or invent a support contact; coaches
use the private channel supplied by their pilot organizer.

`node scripts/check-demo-entry.cjs` (also in `npm run test:reliability`) transpiles
the actual page/components and renders landing/help with React's static renderer.
Fetch is forbidden and counted; the test checks CTA destinations, sample/support
disclosures and the absence of dead static buttons or the unverified mailbox.
Next navigation/image/link are adapted for Node. This is not browser navigation,
DOM accessibility, mobile layout, real authentication or live support validation.
