# REGRETS

This document records what we wish we had done, where we spent time less
effectively than we should have, and what advice we would give to a future
engineer picking up this project.

## Things We Wish We Had Gotten To

### Testing the installer on more machines

At first, I only tested the macOS installer on my own computer, where it worked
without major issues. Later, we found that some other macOS machines had
permission or quarantine-related problems when opening the app or disk image.
For example, some users may need to run a command such as:

```bash
xattr -cr "/path/to/Paper Research Agent.dmg"
```

This is probably related to macOS Gatekeeper quarantine attributes and the fact
that the app is not notarized with an Apple Developer certificate. Joining the
Apple Developer Program costs $99 per year, so we decided not to do that for
this project. We also did not provide a Windows installer, which made the app
less convenient for Windows users.

In hindsight, we should have tested the installer earlier on clean machines and
documented the macOS security workaround more clearly.

### Offering an installer with a bundled small model

Someone suggested that the installer could include a small local model so users
without a technical background would not need to install Ollama or download a
model separately. I initially did not plan to adopt this idea because bundling a
model would make the installer much larger.

Looking back, a better compromise would be to provide two installer options: a
lightweight installer without a model, and a larger beginner-friendly installer
that includes a small model. This would let technical users keep the download
small while making the app easier to try for non-technical users.

## Where Time Was Wasted

The initial tool design was not as clean as it should have been. Every time we
changed a tool interface, we also had to update the evaluation scenarios and
rerun the evals. This created extra work and made iteration slower than
necessary.

For an agent project, tool design is not just an implementation detail. It
directly affects model behavior, evaluation design, and how easy it is to debug
failures.

## Opportunities We Missed

We missed the opportunity to use post-training or fine-tuning to improve a small
model on our specific paper-research tasks. Some smaller models struggled with
tool calling, following constraints, or producing reliable bibliography updates.
Fine-tuning a small model on our task format, tool calls, and successful
examples could have made the local-model experience stronger without requiring
users to rely on a large cloud model.

## What We Would Do Differently

We would spend more time designing the tool calls before implementing the
evaluation suite. In particular, we would first think through the user's actual
workflow: searching for papers, filtering results, choosing papers, writing a
bibliography, downloading PDFs, and revising the request across multiple turns.

Then we would define tools that are easy for the model to understand and call
correctly. A better tool design up front would reduce later tool changes, avoid
repeated evaluation rewrites, and make the whole agent easier to test and
maintain.
