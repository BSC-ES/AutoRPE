:html_theme.sidebar_secondary.remove:

AutoRPE
=======

.. toctree::
   :maxdepth: 2
   :hidden:

   getting_started
   users_guide/users_guide
   developers_guide/developers_guide
   toy_model/index

.. grid:: 1 1 2 2
   :gutter: 3
   :class-container: homepage-hero

   .. grid-item::
      :columns: 12 12 6 6
      :class: homepage-logo-column

      .. image:: _static/logo_lightmode.svg
         :alt: AutoRPE
         :width: 100%
         :align: center
         :class: homepage-logo only-light

      .. image:: _static/logo_darkmode.svg
         :alt: AutoRPE
         :width: 100%
         :align: center
         :class: homepage-logo only-dark

   .. grid-item::
      :columns: 12 12 6 6
      :class: homepage-intro-column

      .. container:: app-hero

         **AutoRPE (Automatic Reduced Precision Emulator)** is a tool designed
         to help with the optimization of the numerical precision of computational
         science models written in Fortran.

         .. container:: homepage-buttons

            .. button-ref:: getting_started
               :ref-type: doc
               :color: primary

               Get started

            .. button-ref:: installation
               :ref-type: ref
               :color: primary
               :outline:

               Installation

            .. button-ref:: users_guide/users_guide
               :ref-type: doc
               :color: primary
               :outline:

               User's Guide

.. container:: as-lead

   Developed at the Barcelona Supercomputing Center, AutoRPE combines source-code
   transformations, reduced precision emulation and experiment management to
   support the exploration of mixed precision in computational science.
   It builds on the `Reduced Precision Emulator <https://rpe.readthedocs.io/en/stable/>`_.

What the tool does
------------------

.. grid:: 1 2 2 3
   :gutter: 3
   :class-container: app-cards

   .. grid-item-card:: :octicon:`code;1.1em` Source analysis
      :link: developers_guide/architecture
      :link-type: doc

      Identify variables, procedures, modules and dependencies in Fortran sources.

   .. grid-item-card:: :octicon:`gear;1.1em` Precision emulation
      :link: users_guide/emulation
      :link-type: doc

      Transform eligible real declarations and generate runtime precision controls.

   .. grid-item-card:: :octicon:`graph;1.1em` Sensitivity analysis
      :link: users_guide/precision_search
      :link-type: doc

      Explore reduced precision configurations using model-specific accuracy tests.

   .. grid-item-card:: :octicon:`cpu;1.1em` Mixed precision
      :link: users_guide/mixed_precision
      :link-type: doc

      Translate selected precision configurations into native Fortran declarations.

   .. grid-item-card:: :octicon:`workflow;1.1em` Workflow management
      :link: developers_guide/code/workflow
      :link-type: doc

      Manage remote jobs, search states and checkpoints.

   .. grid-item-card:: :octicon:`book;1.1em` Toy Model
      :link: toy_model/index
      :link-type: doc

      Explore precision sensitivity with the Lorenz system.

Get in touch
------------

.. grid:: 1 2 2 3
   :gutter: 3
   :class-container: app-cards

   .. grid-item-card:: :octicon:`repo;1.1em` Source code
      :link: https://earth.bsc.es/gitlab/ces/hpc-for-es-team/AutoRPE

      Browse the AutoRPE repository on BSC GitLab.

   .. grid-item-card:: :octicon:`package;1.1em` Python package
      :link: https://pypi.org/project/AutoRPE/

      Install the published package from PyPI.

   .. grid-item-card:: :octicon:`comment-discussion` Ask the team
      :link: mailto:maitane.farinas@bsc.es?subject=AutoRPE%20Inquiry
      :link-type: url

      Contact the AutoRPE team for assistance.
