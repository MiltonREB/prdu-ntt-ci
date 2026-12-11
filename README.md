# PRDU-NTT CI

Public CI mirror for the PRL-06 validation campaign.

This repository contains only what the campaign needs: the frozen NTT source bundle, the SDK sources, the protocols and the workflow. The candidate evidence, audit records and historical reports remain in the private repository.

The workflow builds the native libraries on Linux and Windows, runs the exactness, lifecycle and ABI campaigns, builds and installs both wheels, exercises the container, and runs the preregistered performance holdout.
