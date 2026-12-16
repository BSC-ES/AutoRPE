Precision sensitivity analysis
==============================

Once the RPE-enabled application has been compiled and validated,
AutoRPE can be used to investigate the sensitivity of the application
to reductions in numerical precision.

The objective of this analysis is to identify which variables can
operate at reduced precision while maintaining an acceptable level
of accuracy in the application results.

AutoRPE provides an automated workflow to explore different
precision configurations, execute experiments and evaluate
their results according to user-defined acceptance criteria.


Preparing the analysis
----------------------

Before performing a precision sensitivity analysis, the following
elements should be available:

- A compiled RPE-enabled application.
- The precision namelist generated during the RPE implementation.
- The corresponding Vault.
- A reference experiment against which reduced-precision
  experiments can be evaluated.
- A mechanism to execute the application and evaluate its results.

The preparation and validation of the RPE-enabled application
are described in :doc:`emulation`.


Acceptance criteria
-------------------

The acceptance criteria determine whether the results obtained
using a reduced-precision configuration are considered acceptable.

These criteria are application-specific and should be defined
according to the scientific requirements of the experiment.

Possible acceptance criteria include:

- Differences with respect to reference results.
- Statistical properties of selected output variables.
- Conservation of physical quantities.
- Numerical stability.
- Successful completion of the experiment.

For applications with chaotic behaviour, direct comparison against
a single reference experiment may not be sufficient. In such cases,
statistical comparisons against a reference ensemble may be more
appropriate.

.. important::

   It is the user's responsibility to define acceptance criteria
   that are representative of the scientific requirements of
   the application.


Workflow configuration
----------------------

The precision sensitivity analysis requires the configuration
of both the precision exploration process and the execution
of the application.

The configuration should define the numerical precisions to
be explored, how experiments are executed and how their
results are evaluated.


Precision search
----------------

The precision search consists of evaluating different combinations
of variable precisions to identify which variables can operate
at reduced precision.

For each candidate precision configuration, the general process
consists of:

#. Preparing the corresponding precision namelist.
#. Executing the RPE-enabled application.
#. Evaluating the results against the acceptance criteria.
#. Accepting or rejecting the tested precision configuration.

Since the numerical precisions are controlled through the
precision namelist, the application does not need to be
recompiled between experiments.

Testing variables individually may require a large number of
experiments, particularly for complex scientific applications.
Grouping variables allows multiple precision reductions to
be evaluated within the same experiment.


Executing the workflow
----------------------

The automated precision sensitivity analysis is performed
using the :doc:`/modules/AutoRPE.UtilsWorkflow` methods.


Analysis results
----------------

The results of the precision sensitivity analysis allow users
to distinguish between variables that can operate at reduced
precision and variables that require higher precision.

The resulting precision configuration can be used as the
starting point for the generation of native mixed-precision
source code.

.. note::

   A precision configuration that satisfies the acceptance
   criteria for a particular experiment may not necessarily
   be suitable for different application configurations,
   simulation lengths or initial conditions.

Additional validation is recommended before adopting the
selected precision configuration in production simulations.

The generation of native mixed-precision source code is
described in :doc:`mixed_precision`.