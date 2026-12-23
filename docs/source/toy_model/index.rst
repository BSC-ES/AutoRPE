Toy Model
=========

The AutoRPE toy model is based on the Lorenz system, a simplified dynamical
system that exhibits chaotic behaviour. It provides a small Fortran application
for experimenting with numerical precision and exploring the capabilities of
AutoRPE.

The Lorenz system is particularly relevant in this context, as many
computational science applications involve non-linear dynamics and exhibit
sensitivity to small numerical perturbations.

The toy model can be executed locally and includes a Jupyter notebook
demonstrating the AutoRPE workflow, from the automated implementation
of RPE in the Fortran source code to the management of variable precisions,
the execution of reduced-precision simulations and the analysis of their
numerical results.

Model description
-----------------

The Lorenz system is defined by three coupled ordinary differential
equations:

.. math::

   \frac{dx}{dt} = \sigma (y-x)

.. math::

   \frac{dy}{dt} = x(\rho-z)-y

.. math::

   \frac{dz}{dt} = xy-\beta z

where :math:`\sigma`, :math:`\rho` and :math:`\beta` are the model
parameters, and :math:`x`, :math:`y` and :math:`z` are the state
variables.

For certain values of :math:`\sigma`, :math:`\rho` and :math:`\beta`,
the Lorenz system exhibits chaotic behaviour, characterised by a
strong sensitivity to initial conditions. Small perturbations,
including those introduced by numerical rounding errors, can lead
to significantly different trajectories over time. This makes the
Lorenz system a suitable test case for investigating the effects
of reduced numerical precision.

Requirements
------------

Before running the toy model, make sure that AutoRPE and its required
dependencies are installed (see :ref:`installation`).
A Fortran compiler and a Python environment with Jupyter are also
required to execute the tutorial locally.

Getting the toy model
---------------------

The source code and tutorial notebook are available in the AutoRPE
repository.

From the root of the repository, the model source code can be found
in the following directory:

.. code-block:: bash

    cd AutoRPE/AutoRPE-Tests/ImplementRPETests/sources/lorenz/

Run locally
-----------

The toy model can be executed on a local machine without access to
an HPC platform.

The accompanying Jupyter notebook provides a step-by-step tutorial
for applying AutoRPE to the Lorenz system:

.. toctree::
   :maxdepth: 1

   lorenz