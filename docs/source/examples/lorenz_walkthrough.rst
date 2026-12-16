Lorenz walkthrough
==================

From the repository root, install AutoRPE in editable mode and install the notebook dependencies from docs/requirements.txt. Open Examples/lorenz.ipynb in a Python notebook environment. A Fortran compiler and access to the external RPE repository are needed for compilation.

The notebook creates a temporary directory, transforms the Lorenz source fixtures and generates a precision namelist. In the transformation cell, use the current function signature:

.. code-block:: python

   vault = Implement_RPE(str(input_dir), str(output_dir),
                         preprocess_files_blacklist, [".f90"])

Generate the namelist and inspect the variable comments to identify the position vector X. The original notebook uses ID 12; verify the ID against your generated namelist before using it. Compile the transformed sources using the supplied helper functions, run a 52-bit reference, then vary the selected precision and compare the resulting CSV trajectories.

The notebook illustrates 3D trajectories and time series. Divergence in a chaotic system is expected to depend on precision and simulation duration. The example is illustrative, not a universal acceptance criterion for climate models. Clean up temporary files when finished.
