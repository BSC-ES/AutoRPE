:orphan:

Workflow internals
==================

BinaryTreeSearch orchestrates setup, root validation, search and checkpoint
recovery. BinaryTree tracks job states and manages progression. Job represents
candidate variable sets and implements splitting strategies. ExceptionManager
handles special search cases. RemoteManager generates job scripts and namelists,
submits jobs and evaluates results. Communicator implements SSH and SFTP operations.

The workflow depends on model-specific templates, a remote Slurm environment
and an accuracy-test implementation. Keep scheduler failures distinct from
scientific rejection when interpreting results. See the :doc:`/modules/AutoRPE.UtilsWorkflow`
for constructor signatures and methods.
