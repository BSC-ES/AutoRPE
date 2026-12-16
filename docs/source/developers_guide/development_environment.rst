Development environment
=======================

This section describes how to set up a local development
environment for AutoRPE.

Installing AutoRPE for development
----------------------------------

Developers should install AutoRPE from the source code rather
than using the distributed package from PyPI.

After cloning the repository, create and activate a Python
virtual environment:

.. code-block:: bash

   cd AutoRPE

   python -m venv .venv
   source .venv/bin/activate

Install AutoRPE in editable mode:

.. code-block:: bash

   python -m pip install -e .

An editable installation allows modifications to the Python
source code to be used directly, without reinstalling
AutoRPE after each change.


Verifying the installation
--------------------------

To verify that Python is using the local development version
of AutoRPE, run:

.. code-block:: bash

   python -c "import AutoRPE; print(AutoRPE.__file__)"

The displayed path should correspond to the local repository
being used for development.


Debugging
---------

AutoRPE can be debugged using standard Python debugging tools
or an integrated development environment (IDE).

When configuring a debugger, ensure that the Python
interpreter corresponds to the virtual environment in
which AutoRPE has been installed in editable mode.

For instructions on running the test suite, refer to
:doc:`testing`.