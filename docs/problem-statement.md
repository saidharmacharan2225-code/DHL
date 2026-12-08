# Problem statement

## The short version

When a shipment is going to be late, the people who could fix it usually find out after it's too late to do anything cheap. Disruptions, congested hubs and customs holds build up while the shipment is still moving, but the signals sit in different systems and nobody connects them to the specific shipments that will miss their promise. By the time a customer complains, the remaining options are expensive (an emergency air upgrade) or none at all.

Sentinel turns that around: score every shipment in flight for delay risk, say what is driving the risk, offer concrete fixes with their trade-offs, and push the risky ones into a queue that someone owns.

## How the problem was chosen

I listed 20 problems that show up in DHL's own publications and in trade press, then scored each on five things:

1. **Evidence.** Does DHL itself, or credible press, describe it as a real cost or priority?
2. **Software reach.** Can software alone move the needle, or does it need robots, aircraft or contracts?
3. **Buildable and honest.** Can it be built and demonstrated end to end without private data, and without faking results?
4. **Breadth.** Does it exercise a real product (ML, real-time, workflow, analytics) rather than one model in a notebook?
5. **Reach.** How many DHL divisions does it touch (Express, Global Forwarding, Supply Chain, eCommerce)?

### The 20 problems

| # | Problem | Notes | Picked? |
|---|---|---|---|
| 1 | **Late shipments found too late (reactive exception handling)** | Disruptions, congestion and customs holds are visible somewhere, but not tied to the shipments they will hit | **Yes** |
| 2 | Supply chain disruption awareness | DHL has run Resilience360 for this at the network and supplier level since 2017 | Folded into 1 |
| 3 | Customs clearance delays from bad or missing documents | DHL's own guides name missing documents and wrong HS codes as leading causes | Folded into 1 (customs pre-clear) |
| 4 | HS code misclassification | DHL already offers AI suggestions in MyGTS; needs real tariff data to do honestly | No |
| 5 | Failed last-mile delivery attempts | Real cost; needs address and recipient behavior data that can't be simulated credibly | No |
| 6 | Last-mile route optimization | Well served by existing vendors | No |
| 7 | Warehouse picking labor shortages | DHL's answer is robotics (Locus AMRs), hardware first | No |
| 8 | Peak season capacity planning | Needs years of real volume data | No |
| 9 | Air freight capacity and booking | Commercial and contractual problem as much as software | No |
| 10 | Emissions reporting per shipment | Strategy 2030 priority; partly covered here as a planner objective | Partly |
| 11 | Choosing lower-carbon modes without missing SLAs | Covered by the planner's time, cost and CO2e weighting | Partly |
| 12 | Hub congestion and dwell time | One of the risk drivers modeled here | Folded into 1 |
| 13 | Carrier and subcontractor reliability | One of the risk drivers modeled here | Folded into 1 |
| 14 | Proactive customer communication about delays | Needs the prediction first; a natural next feature | Future |
| 15 | Inaccurate ETAs | The model's delay regression gives a predicted ETA | Folded into 1 |
| 16 | Returns handling in e-commerce | Separate domain | No |
| 17 | Damage and claims | Needs real claims data | No |
| 18 | Cold chain and temperature excursions | Needs IoT sensor data | No |
| 19 | Fraud and parcel theft | Sensitive, needs real data | No |
| 20 | Fragmented tracking across systems | The control tower view addresses this inside one tool | Folded into 1 |

Problem 1 scored highest. It has clear evidence, software alone can act on it, it can be simulated honestly with a known ground truth (so the model's accuracy is measurable rather than claimed), and it pulls in four other problems on the list as inputs or outputs.

## Research evidence

These are the sources I relied on. Most are DHL's own material, which tells you what DHL treats as a priority but is not independent evidence of results. I've said where that matters.

- **Disruption risk is a known, long-running concern at DHL.** DHL launched Resilience360 in 2017 to combine a risk index across roughly 30 risk categories with customer supply chain data, and later let customers link it to their transport management systems so they could see which shipments sat near an incident. That shows the gap Sentinel fills: knowing an incident exists is different from knowing which shipments it will make late and what to do about them. ([SCMR, Resilience360 launch](https://www.scmr.com/article/dhl_launches_next_phase_resilience360_risk_management_tool/Risk_Management), [DHL press release on AI in Resilience360](https://group.dhl.com/en/media-relations/press-releases/2019/dhl-adds-ai-advancements-to-resilience360-platform.html))
- **Customs holds are mostly a data problem.** DHL's own guides list incomplete or inaccurate documents and wrong HS codes among the main causes of customs delays, and its article on AI in customs names "shipment exception management" as a common place to start. This is why incomplete documents are a risk factor in the model and customs pre-clearance is one of the planner's options. ([DHL, AI for customs clearance](https://www.dhl.com/discover/en-global/logistics-advice/import-export-advice/ai-for-customs-clearance))
- **DHL sees predictive analytics as a way to get ahead of disruption.** The 2024 Logistics Trend Radar groups several AI trends together, including advanced analytics for forecasting, and DHL's guides describe catching disruptions such as shipments held at customs early enough to set up alternatives. These are DHL's own claims. ([DHL, AI trends in logistics](https://www.dhl.com/global-en/delivered/innovation/ai-trends-in-logistics.html))
- **Late and failed deliveries cost real money.** Industry estimates put a failed last-mile delivery at roughly $17 each, and DHL's own guidance notes that second and third attempts add labor, fuel and storage costs. These figures are for the last mile, not DHL specifically. ([FreightWaves](https://www.freightwaves.com/news/solving-for-last-mile-delivery-failures), [DHL, last mile solutions](https://www.dhl.com/discover/en-br/logistics-advice/import-export-advice/last-mile-solutions))
- **Emissions are a board-level target, so fixes can't ignore CO2e.** Under Strategy 2030, DHL added "Green Logistics of Choice" as a fourth bottom line, targets logistics emissions below 29 million tonnes CO2e by 2030, and names aviation as its largest emissions source. A recovery tool that always reaches for an air upgrade works against that, which is why the planner shows CO2e for every option and lets the controller weight it. ([DHL Group, sustainability](https://group.dhl.com/en/sustainability.html), [DHL, Green Logistics of Choice](https://www.dhl.com/global-en/delivered/responsibility/new-bottom-line-green-logistics-of-choice.html))
- **For contrast, warehouse labor is being solved with hardware.** DHL's response to picking labor shortages is autonomous mobile robots from Locus, with vendor-reported productivity gains. That's part of why I didn't pick warehouse labor: the lever is physical. ([DHL Supply Chain and Locus](https://www.dhl.com/global-en/delivered/innovation/locus-robotics-robotic-picking.html))

## Who it's for

- **Control tower controllers** in a forwarding or express operations center who own a region or a customer portfolio and need to know, each shift, which shipments to work on first.
- **Operations leads** who need to see whether the team is keeping up (SLA performance, open cases by cause) and whether delays are concentrating on certain lanes.
- **Analysts and data scientists** who need to see how well the risk model performs and retrain it as new deliveries come in.

## What success looks like

- Risky shipments are flagged while there is still time to act (risk is scored from the moment of booking, and on every simulation tick).
- The flag is right often enough to trust. On the simulated data, model v1 reaches ROC AUC 0.81 on held-out shipments, and 73% of the 10% highest-risk shipments really were late (the base rate is 23%).
- A controller can go from flag to applied fix in a few clicks, and see the effect on risk immediately.
- Every action is attributable (audit log) and every case has an owner and a deadline.

## What this is not

It is not connected to any DHL system and does not use DHL data. The network's hub locations are real airports and seaports; lanes, carriers, prices, customers and every shipment are synthetic, generated by a simulator whose delay mechanics are written down in [architecture.md](architecture.md). The model's accuracy figures describe how well it learns that simulator, not how it would do on real DHL traffic.
