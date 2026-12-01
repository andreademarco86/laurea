# Astronomical instrumentation: technical checklist

## Scope

Use for work whose main contribution is an instrument, a subsystem or the method of building, characterising or operating one: telescopes and optics (optical, infrared, radio, X-ray and gamma-ray), detectors and receivers, spectrographs and polarimeters, adaptive optics, space and balloon payloads, digital back ends (channelisers, beamformers, correlators, FPGA, GPU or neuromorphic hardware), real-time signal processing and detection pipelines (dedispersion, transient and pulsar searches, RFI mitigation), calibration systems, and instrument control and data-acquisition software.

Combine with `physics-checklist.md` (measurement, units, error analysis) always; with `astro-ml-checklist.md` when the instrument's data or a learned component is evaluated on astronomical signals; with `computing-checklist.md` for software, firmware and systems engineering; and with `ml-cv-checklist.md` when machine learning is a main component. Skip items that do not apply. Log every hit with section, page and severity.

## Requirements and set-up

- **Science drivers and requirements**: the science case the instrument serves, and the requirements that follow from it (sensitivity, resolution, field of view, bandwidth, time resolution, latency, dynamic range, stability), stated with numbers before the design is described.
- **Operating conditions**: site or orbit, environment (temperature, vacuum, vibration, radiation, RFI), data rates and duty cycle. Are the tests run under those conditions, or under easier ones?
- **Test set-up described** well enough to repeat: hardware, firmware and software versions, reference sources, signal generators or injected signals, test equipment and its calibration.
- **Real or simulated**: which results come from hardware (lab, on-sky, in-orbit), which from simulation, and which from models. Simulated performance must never read as measured performance.
- Data used for verification: provenance, observing set-up, and whether it is representative of the conditions the instrument is meant for.

## Method and design

- **Design trade-offs** justified against alternatives, with the criteria used (performance, cost, power, mass, complexity, risk, schedule).
- **Budgets**: noise, throughput, wavefront error, timing, data-rate, power, mass or thermal budgets, as relevant, with margins. Does each term come from a measurement, a datasheet or an assumption?
- **Modelling fidelity**: optical (ray tracing, tolerancing, stray light), RF and electromagnetic, thermal and mechanical models, and the assumptions they rest on. Are the models validated against measurement?
- **Signal processing**: the algorithm and its parameters (channelisation, dedispersion plan and trial spacing, beamforming weights, matched filters, thresholds), fixed-point or reduced-precision effects, and the processing rate achieved against the real-time requirement at the full data rate.
- **Calibration**: the strategy (flux, bandpass, phase, polarisation, wavelength, flat-field, timing), its reference standards, and how often it must be repeated to stay valid.
- **Hardware implementation**: resource use (FPGA logic and memory, GPU occupancy, neuromorphic cores and synapses), clocking and timing closure, and whether the design scales to the full system (all channels, beams, antennas or dispersion measures).

## Evaluation

- **Verification against the requirements**, one by one: met, not met or not yet tested, with the measurement behind each. Lab, end-to-end and on-sky tests where claimed.
- **Field-standard figures of merit**: e.g. system temperature or SEFD, noise-equivalent power, read noise and dark current, quantum efficiency, throughput, Strehl ratio, PSF and encircled energy, spectral resolution, timing accuracy and stability (Allan deviation), latency, sustained real-time factor, and energy per operation or per sample.
- **Detection performance** for search pipelines: completeness and false-alarm rate measured by injection-recovery as a function of S/N, width, dispersion measure or flux, with real noise and RFI, not only ideal Gaussian noise; recovery of known sources (pulsars, catalogued bursts, standard stars).
- **Fair comparison** with existing instruments, back ends or pipelines (e.g. established dedispersion or search codes, previous receivers), on the same data, the same parameter ranges and comparable hardware, with each one reasonably tuned.
- **Uncertainty and repeatability**: error bars on measured figures, repeated measurements, temperature and time stability, and unit-to-unit variation where several units are built.
- **Maturity**: the stage reached (concept, simulation, lab prototype, field-tested, operational; or the technology readiness level) stated honestly, with the steps that remain.

## Threats to validity

- Simulated, modelled or datasheet values presented as measured performance.
- Tests under idealised conditions (Gaussian noise, no RFI, small bandwidth, few channels, short runs) with conclusions drawn for the full instrument.
- Best-case results without the distribution; a single favourable observation or test unit.
- A comparison against an unoptimised baseline, a different data set or a different parameter range; speed-ups that ignore data transfer, I/O or pre-processing.
- Real-time claims measured on a reduced problem and extrapolated to the full data rate without the scaling being shown.
- Quantisation, reduced precision or spike-based encoding changing the science output (lost sensitivity, smeared pulses, biased fluxes) without being measured.
- Unit and convention slips: dB versus linear, Jy versus counts, single- versus double-sideband, peak versus mean, one- versus two-sided noise.
- Calibration that drifts between calibration and measurement, or the same data used to calibrate and to assess.
- Designs, firmware or code not available, so the results cannot be checked or reused.
- "First" or "novel" claims without a search of instrumentation proceedings, where much of this field is published.

## Literature

- Instrumentation venues: Proc. SPIE (Astronomical Telescopes + Instrumentation; Optics + Photonics), JATIS, the Journal of Astronomical Instrumentation, PASP, Experimental Astronomy, RAS Techniques and Instruments, Astronomy and Computing, the instrumentation sections of A&A, MNRAS, ApJS and AJ, and Radio Science.
- Hardware and signal processing: IEEE journals and conferences (e.g. on signal processing, FPGAs, neuromorphic computing), and the CASPER collaboration's papers for radio back ends.
- The papers describing the instruments, facilities and pipelines the work builds on or competes with, and their published performance figures.
- Search NASA ADS (including conference proceedings), the SPIE Digital Library and IEEE Xplore.

## Level expectations

- **BSc**: a clear account of a subsystem, a test set-up or a simulation, with measurements or results honestly reported and compared with a requirement or a datasheet.
- **MSc**: a working prototype, characterisation or substantial simulation of a subsystem, verified against stated requirements, with a fair comparison and an honest account of what remains; some element new to the student's context, such as a new design, a new combination or a new measurement.
- **PhD**: an instrument, subsystem or method that advances what can be built or measured, verified under realistic conditions (lab and, where feasible, on-sky or in the target environment), compared fairly with the state of the art, and good enough to inform or be adopted by real instruments.
