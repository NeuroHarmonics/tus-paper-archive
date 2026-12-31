# Inclusion criteria

## Criterion

A paper is included when it reports an original ultrasound exposure delivered to neural tissue with the intent of modulating its function. A paper that does not is excluded.

The criterion is equivalent to asking whether the paper contributes a row to the parameter tables. The archive exists to make acoustic dose and pulse timing comparable across the literature, and a paper that did not sonicate neural tissue has no row to contribute. The criterion can therefore be checked from the methods of a paper, and it bounds the archive without a separate rule for each adjacent field.

### Conditions

All four conditions are required.

| | condition | what it excludes |
|---|---|---|
| A | Original. The authors performed the exposure themselves. | Reviews, meta-analyses, commentary, editorials, textbook chapters |
| B | Ultrasound. Acoustic energy at or above about 20 kHz, delivered as a sustained waveform at a carrier frequency. | Vibration, shockwave and transcranial pulse stimulation, magneto-acoustic, electrical, optical and audible-sound stimulation |
| C | Delivered to neural tissue. The acoustic focus was placed on neural tissue: neurons, nerves, ganglia, plexus, brain, spinal cord, retina or an invertebrate nervous system, in culture, slice, in vivo or in the clinic. | Devices, transducers, phantoms, water-tank characterisation, field simulation and computational models, and organs whose response is neurally mediated (see the note on C) |
| D | Intent is to modulate function. Not to destroy tissue, open a barrier, deliver an agent or image. | Ablation, MRgFUS thalamotomy, blood-brain barrier opening, drug and gene delivery, sonothrombolysis, imaging |

Note on A. An exposure is recorded once, from the first paper that reports it. A later paper that reanalyses the data of an exposure already reported, or pools reports of exposures already published, contributes no new parameter row and is excluded under E3, even when its authors performed the exposure. A paper that adds participants or sessions is a new exposure and is included. The main report of a trial is the record of its exposure, even when a secondary analysis was published first; once the main report is published, the earlier secondary analysis is excluded under E3. Until then, a secondary analysis is the first report of that exposure and is included.

Note on C. The focus must be on the nerve, not on an organ the nerve serves. Ultrasound aimed at the spleen, gut, heart, kidney or bladder is excluded even when the effect is neurally mediated and the authors call it neuromodulation. Ultrasound aimed at the cervical vagus nerve, a ganglion or a nerve plexus is included. C is decided by where the focus sits, because that is what the parameter tables describe: an exposure to the spleen and an exposure to the vagus nerve are not comparable dosimetry even when they share a mechanism. For the same reason, unfocused therapeutic ultrasound applied over a body region in physiotherapy, a wrist, a shoulder or the lumbar spine, is not an exposure of a nerve that runs beneath it, even when nerve conduction is measured. C holds when the paper names the nerve as the target, focused or not, and fails when it names a region or a joint.

Note on C, cell lines. An immortalised cell line is neural tissue only where the paper works with it as neurons: a neuronal line, or a line the authors differentiated into a neuronal phenotype before the exposure. An undifferentiated line of non-neural origin is not, however the line is usually employed and whatever markers it can express. PC12, a rat adrenal pheochromocytoma line, is excluded under E2 when exposed undifferentiated, and included when the paper differentiates it with nerve growth factor first. Primary cultures of neurons or glia are native tissue and are unaffected by this note.

Note on C, native tissue. The tissue must be native. Tissue engineered to respond to ultrasound, through sonogenetics, gas vesicles, piezoelectric or mechanoluminescent particles or activatable liposomes, belongs to a different field.

Note on D. Repair is not modulation. Ultrasound that makes a nerve regrow, a stem cell proliferate or an oligodendrocyte myelinate changes what the tissue is, not what it is doing. That literature is large and is a different field from ultrasonic neuromodulation, with its own conduits, scaffolds and growth assays. It is excluded under E9.

D is decided by the purpose of the exposure, not by the endpoint or the disease. A paper that sets out to build, calibrate or validate a device is judged the same way: if one of its arms delivers ultrasound to neural tissue to change what it is doing, that exposure satisfies D and the paper is included, whatever the title says. What fails D is an exposure that exists to demonstrate the device, where the tissue is there to show that nothing happened to it. Ultrasound delivered to native neural tissue to change what it is doing satisfies D whatever the study measures and whatever condition it hopes to treat: this includes protecting tissue from injury, reducing its inflammation or pathology, and altering a cellular state such as autophagy or glial reactivity. These studies use the same exposures as the rest of the archive, often over many sessions, and their parameter rows are comparable dosimetry. A record whose paper measures no neural activity carries `direction_of_effect: not_assessed` and is found by its readouts. Compte 2023 is included because it sonicates the substantia nigra to protect dopaminergic neurons. Kim 2026 is included because repressing TRPA1-dependent astrocyte reactivity is a change in what the tissue is doing. Glia in the brain or in culture are neural tissue under C.

E9 is a decision about the scope of the archive rather than a property of a paper. Every paper excluded under it is listed with its DOI in `data/parked-regeneration.md`, so that the decision can be reversed by re-screening that list.

### Not criteria

- Completeness of reporting. A study that delivers an exposure and states no parameters is included with every parameter `not_reported`, so that the rate of omission can be measured.
- Quality. Impact factor, sample size and author reputation are not considered.

### Rationale for the boundaries

Devices. Transcranial ultrasound hardware descends from HIFU, and the same transducers appear in ablation, blood-brain barrier and neuromodulation papers. A rule that admitted devices used for TUS would admit that whole lineage. Condition C asks only whether the paper sonicated neural tissue with the device. A CTX-500 characterised in a water tank is excluded; the same transducer applied to a motor cortex is included.

Modelling. Simulation of transcranial fields is an unbounded literature, and much of it serves ablation. A k-Wave study of skull aberration models a field; it does not sonicate a neuron, so it is excluded. This excludes the SONIC and NICE neuron models among others; the loss is accepted because modelling of neuromodulation has no boundary that can be stated as a rule.

Reviews. No original exposure, so excluded under condition A.

---

## Exclusion codes

E1 to E6 and E9 each negate one condition or the native-tissue qualifier; E7, E8 and E10 concern the publication rather than the exposure. The first code that holds is cited.

- E1. No ultrasound. No acoustic energy applied at all. (Condition B.)
- E2. Nothing neural was sonicated. Phantom, water tank, excised skull, cadaver, non-neural tissue, simulation or model only, or a device characterised without application to neural tissue. (Condition C.)
- E3. Not the authors' own exposure. Review, systematic review, meta-analysis, perspective, commentary, editorial, a letter commenting on others' work, book chapter, a report summarising others' data, or a reanalysis or pooled report of an exposure already reported (see the note on A). Also any article in JoVE (Journal of Visualized Experiments), which demonstrates a protocol rather than giving the first report of an exposure. A research letter that reports the authors' own exposure is an original report and is judged on the four conditions like any other paper. (Condition A.)
- E4. The intent is not modulation. Thermal ablation, MRgFUS thalamotomy, capsulotomy, pallidotomy, HIFU lesioning, histotripsy, blood-brain barrier opening, drug or gene delivery, sonothrombolysis, lithotripsy, diagnostic or functional imaging, physiotherapy of non-neural tissue. Applies even when a neural or behavioural outcome is reported. E4 applies to an exposure whose stated purpose is to open the blood-brain barrier or to deliver an agent, and to any arm given with microbubbles or another agent; clearance of solutes or debris by ultrasound alone is judged under D like any other purpose. (Condition D.)
- E5. The stimulus is not ultrasound. Transcranial pulse stimulation and other shockwave methods, magneto-acoustic stimulation, mechanical vibration, membrane-tension steps, pipette pressure, audible sound or infrasound, electrical current, light. Also ultrasound used as a wireless power link to an electrically stimulating implant, or as the imaging modality for some other stimulus. (Condition B.)
- E6. Engineered sensitisation. The response depends on an introduced agent: sonogenetics, transgenes conferring ultrasound sensitivity, gas vesicles, nanobubbles, piezoelectric, Janus or mechanoluminescent particles, activatable liposomes. (Native-tissue qualifier.)
- E7. Not a citable publication. No DOI or equivalent stable identifier; slide decks, blog posts, marketing material. Dissertations and theses at any level, whatever identifier they carry: the work enters the archive when it is published as a paper. A repository copy of an article published elsewhere, and a data or code deposit, for the same reason: the article is the publication. Retracted papers are recorded with the retraction notice.
- E8. Conference output. Anything published through a conference: meeting abstracts, poster abstracts, proceedings summaries, and full peer-reviewed proceedings papers (IEEE EMBC, IUS, UFFC and MEMS, ACM, SPIE proceedings, Journal of Physics Conference Series). Excluded as a class, applied by `common.is_conference()` rather than by judgement; see the note below.
- E9. The purpose of the exposure is to make neural tissue grow or regrow: regeneration, remyelination, neurogenesis, proliferation, differentiation or neurite outgrowth stated as the aim of the exposure, or an exposure to a transected, crushed or conduit-bridged nerve, a spinal cord lesion, or a stem or progenitor cell culture. A growth measure among a paper's endpoints does not by itself make E9 apply; the stated aim does. Protection, anti-inflammatory and disease-modifying aims are not E9. (Condition D.)
- E10. The full text is not in English. Every number is published with the sentence it was read from so that a reader can check it. A sentence in another language does not serve that purpose for most readers, and a machine translation is not the paper's own words. Applied by `common.text_language()` on the extracted text rather than by judgement: a text is out when most of its letters are in a non-Latin script, or when the common function words of another language clearly outnumber the English ones. An English abstract on a paper written in another language does not bring it in. The paper enters when an English version or a published translation exists.

Note on E8. Meeting abstracts rarely carry parameters, and many are superseded by a full paper already in the archive, so keeping them would double-count those studies in every aggregate. Proceedings PDFs also interleave abstracts, so the extracted text of one carries its neighbours'. Full proceedings papers often do report parameters, but admitting them would need a decision per paper, so conference output is excluded as a class by a deterministic rule. The cost is a small number of studies whose only publication is a proceedings paper; such work enters when it is published as a full paper.

Screening is on the methods, not the title. Where only a title is available and it does not settle all four conditions, the verdict is `unspecified`.

---

## Borderline cases

When the four conditions cannot all be settled from the text available, the verdict is `unspecified`, with the condition that could not be settled and the reason:

```json
{"verdict": "unspecified", "reason": "which condition could not be settled, and why"}
```

These papers are read a second time with fuller text, and those still unsettled are decided by a person. A decision that recurs is added to the worked examples. A paper that resembles a worked example is returned as `unspecified` rather than decided by the resemblance.

---

## Worked examples

Cases in which the verdict is not obvious from the title or abstract.

| paper | verdict | which condition decides it |
|---|---|---|
| MRgFUS thalamotomy for essential tremor | exclude | D. Ultrasound to neural tissue with a tremor outcome, and still ablation. Applying ultrasound to the brain is never sufficient on its own. |
| Subthreshold test sonications during an MRgFUS thalamotomy, analysed afterwards for reversible tremor effects | exclude | D. The test sonications are part of the ablation procedure. They are included only when the paper shows they were neuromodulation-style pulses rather than standard thermal test sonications. |
| Sorum 2024, "Tension activation of K2P channels" | exclude | C. Applies 3.5 MHz ultrasound, but to proteoliposomes and Xenopus oocytes. No neural tissue. |
| Qiu 2019, Piezo1 in neurons | include | All four. The knockdown identifies a native channel's role; it does not confer sensitivity. |
| Hou 2021, gas vesicles as ultrasound actuators | exclude | Native-tissue qualifier. The agent is introduced to make the tissue respond. |
| Optoacoustically generated ultrasound on cortex | include | B is satisfied. The source is a laser, but what reaches the tissue is ordinary ultrasound. Transcranial pulse stimulation differs because the waveform itself differs. |
| MR-ARFI focal-spot localisation in a phantom | exclude | C. Nothing neural was sonicated. |
| The same MR-ARFI used to verify a focus during a neuromodulation session | include | C is satisfied: that session sonicated neural tissue. |
| Eldirdiri 2026, MR-ARFI in rat brain to evaluate targeting before neuromodulation, with no neural outcome | exclude | D. Neural tissue was sonicated, but to characterise the focus. No session modulated anything. |
| A TUS protocol given to people only to measure how audible it is | include | D. The pulse is a neuromodulation pulse and its auditory effect is a neural effect, as in the auditory-confound studies in the archive (Braun 2020, Johnstone 2021, Kop 2024). |
| Airborne ultrasound pulses used as a sound stimulus for an animal that hears ultrasound (cricket, bat, rat) | exclude | D. Hearing research with ultrasound as the sound, not ultrasound delivered to modulate neural tissue. Pulsed ultrasound coupled to the head is a different case. |
| A stimulation system sonicating mouse brain only to show that it is safe | exclude | D. The purpose is device safety; any modulation is reported as unintended. |
| A device paper whose title is development and validation, with an arm sonicating neural tissue to change what it is doing | include | D. A paper is not excluded for being about a device. D is decided by the purpose of the exposure, so an arm given to modulate is included however the paper is framed, and the record names the device like any other. |
| Oliveira 2025, a multi-modal stimulator validated on four cell lines, one of them neuronal | exclude | D. The ultrasound was delivered "to ascertain the safety and efficiency of the stimulation device"; the only endpoints are metabolic activity and proliferation, and the neuronal arm changed neither. Proliferation sits on the repair side of the note on D in any case. |
| Pulsed ultrasound aimed at an intracerebral hematoma to fragment the clot | exclude | D. The exposure is aimed at the clot, as in sonothrombolysis, not at neural tissue. |
| Diagnostic B-mode or Doppler given to fetal or embryonic brain to test for functional harm | exclude | D. Diagnostic imaging pulses are excluded whatever is measured. A neuromodulation exposure at diagnostic-level intensity is included, and most neuromodulation papers state that they are within diagnostic limits. The pulse and the purpose decide, not the intensity. |
| Martin 2024, ITRUSST reporting consensus | exclude | A. No original exposure. |
| Nguyen 2025, a Brain Stimulation letter on mechanical artefacts during tFUS of rat hippocampus | include | A. A research letter reporting the authors' own exposure; the article type does not decide condition A. |
| LIPUS for remyelination after stroke | exclude | E9. The stated aim is myelin regrown. See the note on D. |
| LIPUS to a transected sciatic nerve in a conduit, judged on axon counts and walking track | exclude | E9. The stated aim is regrowth across a gap. |
| LIFU after middle cerebral artery occlusion, judged on infarct volume and IgG leakage | include | D. The purpose is to protect cortex, not to regrow it. `direction_of_effect` is `not_assessed`; the readouts are `histology_molecular`. |
| LIPUS to the hippocampus of an Alzheimer model, judged on plaque load, microglia and water-maze performance | include | D. Disease modification is a change in what the tissue is doing. A growth measure among the endpoints does not make it E9. |
| Ultrasound repressing TRPA1-dependent astrocyte reactivity | include | All four. A channel's response is what the tissue is doing, even where the aim is neuroprotection. |
| Pulsed 1 MHz ultrasound over the carpal tunnel for carpal tunnel syndrome, with median nerve conduction measured | exclude | Note on C. The target is the wrist, not the nerve. Compare Ahmed 2022. |
| Schachtner 2026, default-mode connectivity in the patients of Schachtner 2025 | exclude | E3. The exposure is already recorded from Schachtner 2025. See the note on A. |
| A laboratory's pooled symptom and safety report across its published studies | exclude | E3. Every exposure in it is already reported. |
| Liu 2023, FUS alone versus FUS with microbubbles | include | The FUS-alone arm satisfies all four. Only that arm is recorded; the microbubble arm fails D. |
| Xu 2023, ultrasound-powered nerve implant | exclude | E5. Ultrasound is the power link; the neural stimulus is electrical current. |
| Fry 1958, reversible changes in the CNS | include | All four. Age is not a criterion. |
| Ahmed 2022, splenic ultrasound neuromodulation | exclude | Note on C. The focus is on the spleen. The anti-inflammatory effect is neurally mediated and the paper calls it neuromodulation, but the focus is not on a nerve. |
| Ultrasound to the cervical vagus nerve | include | C. The focus is on the nerve itself. |
| Contact focused ultrasound on fingertip skin, with cutaneous receptors named as the target | include | C. Receptor endings are the nerve's own endings, as the retina is. |
| Mid-air haptics: an airborne focused beam on the palm or fingertip | exclude | E5. The beam acts on the skin surface as a pressure stimulus and does not deliver ultrasound into tissue. |
| Hosoi 1998, bone-conducted 40 kHz ultrasound from a vibrator on the neck, heard and recorded by MEG | exclude | E4. Ultrasound used as a sound stimulus, as with airborne ultrasound for an animal that hears it. The bone-conducted ultrasonic-hearing literature is excluded on the same ground. |
| An unfocused transducer swept over the calf along the surface projection of the tibial and peroneal nerves, for pain | exclude | Note on C. A region is treated and the nerve lies beneath it; the paper never names the nerve as the target. Compare the carpal tunnel example. |
| A non-English paper with an English abstract | exclude | E10. The full text decides, not the abstract. |
| Focused ultrasound on the toadfish otolith organs, with afferent firing recorded | include | C. The end organ is the afferent's own receptor, like cutaneous receptor endings; the stimulus is radiation force, not a sound to be heard. |
| LIPUS to the retina to protect ganglion cells after optic nerve crush | include | D. The exposure is aimed at the retina and the stated aim is protection; E9's crushed-nerve clause applies to an exposure aimed at the injury. |
| Ji 2026, LIFU to the lumbar cord below a complete T9-T10 transection, to reactivate dormant circuits | include | D. E9's lesion clause follows the exposure, not the preparation: the beam is on intact cord away from the injury and the aim is to change what it is doing. Compare the retina example. |
| LIUS to undifferentiated PC12 cells, to reduce alpha-synuclein aggregation | exclude | Note on C, cell lines. An adrenal tumour line not differentiated into neurons is not neural tissue, protective aim notwithstanding. |
| A cuprizone study with a protective protocol and a remyelination protocol | include | The protective protocol only; the remyelination protocol is E9, which follows the stated aim of each exposure. |
| Nano-pulsed laser on the head, delivering light and laser-generated ultrasound together | exclude | E5. The light dose cannot be separated and there is no ultrasound-only arm; compare the optoacoustic example, where only ultrasound reaches the tissue. |
| Kiss 2025, multi-focus tremor abstract | exclude | E8, and it is superseded by Shrestha 2026, which is in the archive. |

---

## Excluded papers

Each excluded paper is recorded in `data/excluded.json` with its DOI, title, the condition that failed and the date. The file is the exclusion log in the PRISMA sense, and the monthly sweep skips the DOIs in it.
