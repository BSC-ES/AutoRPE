Managing variable precisions
============================

Once the RPE-enabled application has been compiled, the numerical
precision of individual variables can be controlled through the
precision namelist without modifying or recompiling the source code.

This section describes the structure of the precision namelist
and how it can be used to explore different reduced-precision
configurations.

Precision namelist
------------------

The precision namelist is generated during the RPE implementation
process. By default, it is named ``namelist_precisions``.

The namelist contains an array named
``emulator_variable_precisions``, whose entries specify the
``sbits`` values associated with the transformed variables.

An extract from a generated precision namelist is shown below:

.. code-block:: fortran

   ! namelist variable precisions
   &precisions
   emulator_variable_precisions(0) = 52  ! Variable: temperature  Routine: compute_flux  Module: physics
   emulator_variable_precisions(1) = 52  ! Variable: pressure     Routine: compute_flux  Module: physics
   emulator_variable_precisions(2) = 52  ! Variable: velocity     Routine: update_state  Module: dynamics
   /

Each entry contains the following information:

- **Variable ID:** unique numerical identifier assigned by AutoRPE
  during source-code analysis.
- **Precision value:** number of fraction bits (``sbits``) used
  during precision emulation.
- **Variable:** name of the transformed variable.
- **Routine:** routine to which the variable belongs.
- **Module:** module to which the variable belongs.

The variable name, routine and module are included as comments,
allowing users to locate individual variables within the namelist.

By default, the precision entries are initialised to 52 fraction
bits.

Modifying variable precisions
-----------------------------

The numerical precision of a variable can be modified by changing
its corresponding entry in the precision namelist.

For example, the precision of the previous variables can be
modified as follows:

.. code-block:: fortran

   ! namelist variable precisions
   &precisions
   emulator_variable_precisions(0) = 52  ! Variable: temperature  Routine: compute_flux  Module: physics
   emulator_variable_precisions(1) = 23  ! Variable: pressure     Routine: compute_flux  Module: physics
   emulator_variable_precisions(2) = 10  ! Variable: velocity     Routine: update_state  Module: dynamics
   /

In this configuration:

- ``temperature`` retains double-precision significand precision.
- ``pressure`` emulates single-precision significand precision.
- ``velocity`` emulates half-precision significand precision.

Although the RPE library allows arbitrary intermediate precision
values to be explored, AutoRPE primarily uses ``sbits`` values
corresponding to the fraction widths of the standard IEEE 754
floating-point formats: 52, 23 and 10 bits for double, single
and half precision, respectively.

The modified namelist must be available in the execution
directory when running the application.

.. note::

   Changing the precision namelist modifies the emulated
   numerical precision, not the underlying floating-point
   representation. No recompilation is required.

Precision dependencies
----------------------

Variables within an application are not necessarily independent.
Relationships between variables may arise from assignments,
procedure calls and other source-code dependencies.

AutoRPE identifies and stores these relationships in the Vault
during source-code analysis.

These dependencies should be taken into account when defining
precision configurations, particularly when the selected
configuration will subsequently be used to generate native
mixed-precision source code.

Further information on the information stored in the Vault
is provided in :doc:`vault`.

Managing precision configurations
---------------------------------

Different precision configurations can be explored using the
same compiled RPE-enabled application by modifying or replacing
the precision namelist between executions.

It is recommended to preserve the original precision namelist
as a reference and store the modified namelists together with
their corresponding experiment results.

.. important::

   Preserve the variable identifiers, ordering and comments
   in the generated precision namelist. This information is
   required during subsequent stages of the AutoRPE workflow.

Precision namelists should always be used with the corresponding
RPE-enabled sources and Vault, since variable identifiers may
change when the source code is modified and analysed again.

For automated exploration of reduced-precision configurations,
refer to :doc:`precision_search`.