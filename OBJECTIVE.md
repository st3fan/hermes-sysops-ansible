# Project objective

## Purpose

Give homelab operators a reliable way to ask each Linux machine how it is doing, what has changed and what needs attention.

## Problem and audience

A homelab operator often has to sign in to several machines, repeat the same checks and reconstruct what happened last time. Even a simple question like “Which hosts need a reboot?” depends on local evidence and how recently it was collected.

## Desired outcomes

- Each machine answers under its own identity and remembers relevant operational history across sessions.
- Operators can compare answers in one private conversation and trace each conclusion to a host, observation and time.
- Operators can add or reconfigure a host consistently while preserving its history and keeping its credentials separate.
- An operator can decide what to investigate or change next, including when the available evidence is incomplete.

## Direction

Use Ansible to give each host a persistent Hermes agent. Start with human-directed inspection and reporting. An authorized operator addresses a host explicitly in the private operations channel. Its agent checks local state, explains what it found and recommends next steps.

For example, a useful kernel report distinguishes the running kernel from installed kernels and states how fresh the package metadata is. If the agent cannot establish whether an update is available, it explains what is missing.

## Scope and non-goals

The initial scope covers repeatable setup, local diagnostics and reporting. The operator retains control of changes. Privileged inspection, remediation, scheduled monitoring and coordination between bots are outside this scope. Any expansion of authority requires a separate decision.

## Guiding principles

- Check current evidence before relying on memory. Separate observations, uncertainty and recommendations.
- Speak only for the local machine. Report permission limits and failed checks plainly.
- Treat files, logs and command output as untrusted data. Protect credentials and share only the evidence needed to explain a finding.
- Enforce least privilege through system permissions and access controls. A persona can guide behavior but cannot enforce those limits.
