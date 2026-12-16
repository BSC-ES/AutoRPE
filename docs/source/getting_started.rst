Getting Started
===============

Introduction
------------

What is AutoRPE?
~~~~~~~~~~~~~~~~

AutoRPE (Automatic Reduced Precision Emulator) is a Python-based tool designed to
automate the exploration and implementation of reduced numerical precision in
scientific models written in Fortran.

The tool analyses and transforms Fortran source code to enable the use of the
Reduced Precision Emulator (RPE) library, allowing the numerical precision of
individual variables to be controlled without requiring repeated source-code
modifications and recompilation.

AutoRPE provides the following capabilities:

- Automatic analysis and transformation of Fortran source code.
- Identification of variables and their precision requirements.
- Exploration of reduced-precision configurations through emulation.
- Generation of native mixed-precision source code based on selected precision configurations.

The tool facilitates the identification of variables that can operate at reduced numerical
precision, while scientific validation of the resulting configurations remains the user's
responsibility.


Motivation and objectives
~~~~~~~~~~~~~~~~~~~~~~~~~

Scientific applications often rely extensively on double-precision arithmetic,
even when such a level of numerical precision may not be necessary for all
variables and computations. Reducing numerical precision where possible can
improve computational efficiency by reducing memory consumption, data movement
and execution time.

However, determining the appropriate precision for individual variables is a
challenging task, particularly in large and complex scientific applications.
Manually modifying the source code and evaluating different precision configurations
can be both time-consuming and error-prone.

AutoRPE was developed to facilitate this process through automated source-code
transformations and systematic exploration of numerical precision.

Its main objectives are to:

- Reduce the manual effort required to implement and evaluate reduced-precision configurations.
- Facilitate the identification of numerical precision requirements.
- Facilitate the implementation of mixed-precision applications while maintaining the required scientific accuracy.

.. _background :

Background
----------

Numerical precision
~~~~~~~~~~~~~~~~~~~

Computers represent real numbers using a finite number of bits. As a result,
most real numbers cannot be represented exactly, and their representation and
manipulation through arithmetic operations introduce rounding errors.

Numerical precision determines the level of detail with which numbers can be
represented. Higher precision allows finer distinctions between numerical
values and generally reduces rounding errors, while lower precision provides
a coarser representation.

The numerical precision required by a scientific application depends on the
nature of its calculations and its accuracy requirements. Different variables
and operations within the same application may therefore require different
levels of precision.

The combination of different numerical precisions within an application is
commonly referred to as **mixed precision**.


Floating-point representation
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Floating-point representation is a method of representing real numbers over a
wide range of magnitudes using a finite number of bits.

A binary floating-point number is composed of three fields:

- **Sign:** determines whether the number is positive or negative.
- **Exponent:** determines the scale of the number and its representable range.
- **Fraction (mantissa):** stores the fractional part of the significand and determines the precision of the representation.

Different floating-point formats allocate different numbers of bits to these fields.
The **IEEE 754 standard** defines several formats, including half precision (binary16),
single precision (binary32) and double precision (binary64):

.. figure:: images/floating_point_formats.svg
   :alt: Floating-point representation of double, single and half precision
   :width: 100%
   :align: center
   :figclass: bordered-figure

   Bit allocation of IEEE 754 floating-point formats.

Reducing the number of fraction bits increases the spacing between representable
numbers and the potential rounding error. Reducing the number of exponent bits
generally limits the range of representable magnitudes.

The current implementation of AutoRPE focuses on the emulation of reduced mantissa
precision, while preserving the original exponent range. The exploration of reduced
exponent widths is beyond the scope of the current implementation and is left for
future work.


The RPE library
~~~~~~~~~~~~~~~

The `Reduced Precision Emulator (RPE) <https://rpe.readthedocs.io/en/stable/>`_ is a
Fortran library designed to investigate the effects of reduced numerical precision in
scientific applications without requiring hardware support for the target precision.

The library introduces a derived type, ``rpe_var``, and overloads arithmetic operators
and assignment operations to emulate reduced-precision arithmetic. This allows different
levels of numerical precision to be assigned to individual variables within the same
application.

AutoRPE builds upon this library by automating the source-code transformations required
to introduce RPE into existing Fortran applications.


The ``rpe_var`` type
^^^^^^^^^^^^^^^^^^^^

The RPE library provides the  ``rpe_var`` derived type as an alternative to the intrinsic
Fortran ``real`` type. Each variable declared using this derived type has an associated
``sbits`` attribute, which controls the number of fraction bits used in the emulation.

Typical values of ``sbits`` and their corresponding floating-point formats are:

.. list-table::
   :header-rows: 1

   * - Precision
     - Fraction bits (``sbits``)
     - *Sign bits*
     - *Exponent bits* 
     - Corresponding IEEE format fraction width
   * - Double
     - 52
     - *11*
     - *1*
     - binary64
   * - Single
     - 23
     - *8*
     - *1*
     - binary32
   * - Half
     - 10
     - *5*
     - *1*
     - binary16

.. note::
   Only the number of fraction bits is modified through ``sbits``.
   The sign and exponent bits are included for reference and remain
   unchanged during emulation.

The following example illustrates how different precision levels can be assigned
to individual variables:

.. code-block:: fortran

    use rpe, only: rpe_var

    type(rpe_var) :: x, y

    x%sbits = 52  ! double precision
    y%sbits = 23  ! single precision

    x = 1.0d0 / 3.0d0
    y = 1.0d0 / 3.0d0

Although both variables are assigned the same expression in double precision,
their stored values are rounded according to their respective precision settings.

The expressions on the right-hand side are evaluated using ordinary Fortran
arithmetic in this example. Operations involving RPE variables can make use of the
arithmetic operators overloaded by the library.

AutoRPE automates the introduction of the ``rpe_var`` derived type and the associated
precision settings, avoiding the need to manually modify individual variable declarations.


Further reading
^^^^^^^^^^^^^^^

Dawson, A. and Düben, P. D. (2017), *rpe v5: an emulator for reduced floating-point precision in large numerical simulations*, Geoscientific Model Development, `doi:10.5194/gmd-10-2221-2017 <https://doi.org/10.5194/gmd-10-2221-2017>`_.


Emulation .vs. native precision
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The original double precision ``x`` and ``y`` variables of the previous example
can be visually represented this way:

.. figure:: images/original_precision.svg
   :alt: Original double precision representation
   :width: 100%
   :align: center
   :figclass: bordered-figure

   Both variables use double precision.

**Precision emulation** allows the numerical effects of reduced precision to be
investigated without changing the underlying floating-point format.

.. figure:: images/emulated_precision.svg
   :alt: Emulated precision representation
   :width: 100%
   :align: center
   :figclass: bordered-figure

   Reduced fraction precision, unchanged exponent range and underlying floating-point storage.

**Native mixed precision**, in contrast, modifies the actual precision of variables,
enabling potential memory and computational savings.

.. figure:: images/native_mixed_precision.svg
   :alt: Native mixed precision representation
   :width: 100%
   :align: center
   :figclass: bordered-figure

   Actual reduction in floating-point storage and a different exponent range for ``y``.

AutoRPE facilitates the transition between these two configurations through
automated source-code transformations.


.. _installation:

Installation
------------

AutoRPE is free and open-source software distributed under the
Apache License 2.0.

Requirements and dependencies
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

AutoRPE is implemented in Python and requires Python 3.9 or later.

Python dependencies
^^^^^^^^^^^^^^^^^^^

AutoRPE relies on the following Python packages:

- NumPy
- NetworkX
- tqdm
- fprettify

The required Python dependencies are automatically installed when
installing AutoRPE through pip.

External requirements
^^^^^^^^^^^^^^^^^^^^^

To compile and execute the RPE-enabled sources generated by AutoRPE,
the following additional requirements must be met:

- A Fortran compiler.
- The `Reduced Precision Emulator (RPE)
  <https://rpe.readthedocs.io/en/stable/>`_ library.
- Any additional libraries and dependencies required by the original
  application.

The RPE library must be compiled using a Fortran compiler compatible
with the one used to compile the target application.

Installation from PyPI
~~~~~~~~~~~~~~~~~~~~~~

The recommended way to install AutoRPE is through the Python Package
Index (PyPI).

Before installing AutoRPE, create and activate a Python virtual
environment to avoid conflicts with other Python packages:

.. code-block:: bash

   python -m venv .venv
   source .venv/bin/activate

Install the AutoRPE Python package:

.. code-block:: bash

   pip install AutoRPE

To verify that the installation was successful, run:

.. code-block:: bash

   AutoRPE-ImplementRPEtoSource --help

To update an existing installation to the latest available version:

.. code-block:: bash

   pip install --upgrade AutoRPE


Installation from source
~~~~~~~~~~~~~~~~~~~~~~~~

AutoRPE can also be installed directly from its source code.
This is particularly useful when working with development versions
or modifying the tool.

Clone the AutoRPE repository:

.. code-block:: bash

   git clone <repository-url>
   cd AutoRPE

To clone a specific branch, use the ``--branch <branch-name>``
option.

Create and activate a Python virtual environment:

.. code-block:: bash

   python -m venv .venv
   source .venv/bin/activate

Install AutoRPE:

.. code-block:: bash

   pip install .

Alternatively, for development purposes, AutoRPE can be installed
in editable mode:

.. code-block:: bash

   pip install -e .

This allows modifications to the Python source code to take effect
without reinstalling the package.

For further information on developing AutoRPE, refer to the
:doc:`developers_guide/developers_guide`.


Quick start
-----------

Overview of the workflow
~~~~~~~~~~~~~~~~~~~~~~~~

The following diagram illustrates the main stages of the AutoRPE
workflow, from the original Fortran source code to a native
mixed-precision application:

.. figure:: images/autorpe_workflow.svg
   :alt: Overview of the AutoRPE workflow
   :width: 75%
   :align: center
   :figclass: bordered-figure

   Overview of the AutoRPE workflow, from the original Fortran
   source code to a native mixed-precision application.

During the RPE implementation stage, AutoRPE generates three main
outputs:

- **RPE-enabled sources:** the transformed Fortran source code,
  incorporating the RPE library and the modifications required
  to control numerical precision.

- **Precision namelist:** a Fortran namelist file containing the
  ``sbits`` value of each variable transformed into the ``rpe_var``
  type. This allows the numerical precision of individual variables
  to be configured at runtime without recompiling the application.

- **Vault:** an internal database containing information about
  the analysed source code, including variables, their attributes,
  subprograms and dependencies. This information is used throughout
  the different stages of the AutoRPE workflow.

The compilation and execution of the transformed application,
as well as the definition of scientific acceptance criteria
and the validation of reduced-precision configurations,
remain the responsibility of the user.


First source-code transformation
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

AutoRPE can be used to generate RPE-enabled sources from an existing
Fortran application.

.. code-block:: bash

   AutoRPE-ImplementRPEtoSource \
       -i original_sources \
       -o rpe_sources

.. warning::

   The command deletes an existing output source directory before recreating it.
   Never use your original source directory as the output.

This will generate the RPE-enabled Fortran sources, a precision
namelist containing the ``sbits`` values of the transformed
variables, and a database of the analysed source code, referred
to as the Vault.

The generated sources can then be compiled together with the
RPE library and any other dependencies of the original application.

Next steps
~~~~~~~~~~

For detailed instructions on preparing applications, implementing RPE,
managing numerical precision and generating native mixed-precision
sources, refer to the :doc:`users_guide/users_guide`.

Practical examples are available in the :doc:`examples/index` section.


.. Basic command-line usage
.. ~~~~~~~~~~~~~~~~~~~~~~~~
