Source-code transformations
===========================

AutoRPE uses the information stored in the Vault to
perform two types of source-code transformations:
the implementation of reduced-precision emulation
and the implementation of native mixed precision.

RPE implementation
------------------

The RPE transformation is primarily implemented in
``ImplementRPE.py`` and ``Inserter.py``.

Eligible real variables are converted to the ``rpe_var``
derived type, and the affected expressions, procedure
calls and interfaces are adapted accordingly.

The transformation also assigns numerical identifiers
to the converted variables and introduces the statements
required to initialise their emulated precision and
track their usage during execution.

Native mixed-precision transformations
--------------------------------------

Native mixed-precision transformations use the selected
precision configuration and the dependency information
stored in the Vault to determine which variables should
operate in single or double precision.

The corresponding variable declarations are modified
without introducing the RPE derived type.

The main mechanisms are implemented in
``postproc/UpdateVariablesPrecision.py``.

Post-processing
---------------

Changing the numerical precision of variables can
introduce incompatibilities between expressions,
procedure arguments and interfaces.

The modules in ``UtilsRPE/postproc/`` provide mechanisms
to identify and correct these incompatibilities, insert
precision casts and format the resulting Fortran sources.

The transformation can be applied directly to the
preprocessed sources or transferred to the original
non-preprocessed source files.