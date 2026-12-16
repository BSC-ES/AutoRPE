Workflow management
===================

The ``UtilsWorkflow`` package contains the mechanisms
responsible for coordinating precision sensitivity
analyses, managing simulation jobs and evaluating
different precision configurations.


Precision search
----------------

The precision search is implemented through the
``BinaryTreeSearch``, ``BinaryTree`` and ``Job`` classes.

The search starts with a set of variables to be tested
at reduced precision. If the resulting simulation does
not satisfy the acceptance criteria, the set is divided
into smaller groups that are evaluated separately.

The subdivision of variables takes into account:

- Variable dependencies and clusters stored in the Vault.
- The distinction between global and local variables.
- The modules and subprograms to which variables belong.

Variables belonging to the same dependency cluster
are kept together during the subdivision process.

The ``BinaryTree`` class manages the relationships
between jobs, their execution states and the propagation
of results throughout the tree.


Job management and remote execution
-----------------------------------

Each ``Job`` represents a particular precision
configuration to be evaluated.

The ``Job`` class extends ``RemoteManager``, which
provides the mechanisms for:

- Generating precision namelists and job scripts.
- Submitting and monitoring simulation jobs.
- Retrieving simulation results.
- Identifying previously evaluated configurations.

Each precision configuration is identified by a hash
generated from its variable identifiers and reduced
precision level.

Communication with remote systems is implemented in
``Communicator.py`` using Paramiko, which provides SSH
connections and SFTP file transfers.

The current implementation uses the Slurm workload
manager for job submission and monitoring.


Result evaluation and exception handling
----------------------------------------

Simulation results are evaluated through an
application-specific accuracy test provided to
the workflow.

The workflow distinguishes numerical failures from
execution failures, allowing jobs to be resubmitted
under certain conditions.

The mechanisms implemented in ``ExceptionManager.py``
address situations in which groups of variables satisfy
the acceptance criteria independently but fail when
combined.

Additional precision configurations can be evaluated
by reorganising variable groups or forcing selected
variables to remain at reduced precision during
subsequent tests.