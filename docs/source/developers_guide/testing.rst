Testing and contributing
========================

Running the tests
-----------------

Before running the tests, install AutoRPE in editable
mode and install ``pytest``:

.. code-block:: bash

   python -m pip install -e .
   python -m pip install pytest

From the repository root, run the utility and
implementation tests:

.. code-block:: bash

   python -m pytest AutoRPE-Tests/UtilsRPETests
   python -m pytest AutoRPE-Tests/ImplementRPETests

Individual test files can also be executed:

.. code-block:: bash

   python -m pytest AutoRPE-Tests/UtilsRPETests/test_getter.py


Test organisation
-----------------

The test suite is organised into two main groups:

- **Utility tests** (``UtilsRPETests``): test individual
  source-code analysis and transformation mechanisms,
  including pattern matching, masking, statement
  classification, insertion and extraction.

- **Implementation tests** (``ImplementRPETests``):
  compile original Fortran sources, apply AutoRPE and
  compile the transformed sources against the RPE library.

The implementation tests require a Fortran compiler
and the external emulator setup performed by the test
fixture.

The test cases cover different Fortran constructs,
including derived types, external procedures, associate
constructs, reshape operations and statement functions,
as well as blacklisted files and the Lorenz system.

.. note::

   Successful compilation does not guarantee numerical
   correctness or scientific validity. Similarly, the
   presence of a Fortran construct in the test suite
   does not imply support for all its possible uses.


Contributing
------------

When introducing changes to AutoRPE:

- Follow the existing code structure and naming conventions.
- Add or update tests covering the modified functionality.
- Include a minimal Fortran example when addressing
  source-code analysis or transformation issues.
- Run the existing tests to check for regressions.
- Perform representative application tests when introducing
  model-specific changes.
- Update the relevant documentation and docstrings.

Bug reports should include, whenever possible, a minimal
reproducible example, the AutoRPE version, the command
executed and the corresponding error message.


Building the documentation
--------------------------

The AutoRPE documentation is generated using Sphinx.
To build it locally, install the documentation dependencies
and execute the following commands from the repository root:

.. code-block:: bash

   python -m pip install -r docs/requirements.txt
   make -C docs html

The generated documentation is available in
``docs/build/html``.

To preview the documentation locally, run:

.. code-block:: bash

   python -m http.server 8000 --directory docs/build/html

The documentation can then be accessed at
``http://localhost:8000``.

Notebook execution is disabled during documentation builds
to avoid downloading or compiling external dependencies.
Examples should be executed separately when validating them.