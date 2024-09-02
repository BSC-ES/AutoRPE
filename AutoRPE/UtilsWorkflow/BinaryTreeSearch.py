from logging import root
import signal
import time


class Counter:
    def __init__(self):
        self.count = 0

    def up(self, how_much=1):
        self.count += how_much
        return self.count - 1


class GracefulKiller:
    """
    This class is used to allow the user to stop an analysis at any point creating a pause_checkpoint.pkl which
    can be used in the future to restart the analysis from the same point.

    It uses the signal library to catch signals.
    """
    kill_now = False

    def __init__(self):
        signal.signal(signal.SIGINT, self.exit_gracefully)
        signal.signal(signal.SIGTERM, self.exit_gracefully)
        self.filename = None

    def exit_gracefully(self, signum, frame):
        print("Exit has been activated, will write the checkpoint as soon as possible and exit.")
        self.kill_now = True



class BinaryTreeSearch:
    def __init__(self, communicator, local_folder, analysis_status,
                 job_template, vault,
                 original_precision_level, reduced_precision_level, accuracy_test, max_running_jobs,
                 output_filename,
                 experiment_name="BinaryTreeSearch"):
        # Starting SSH connection
        self.communicator = communicator
        self.max_running_jobs = max_running_jobs
        self.local_folder = local_folder

        # Parameters of the analysis
        self.original_precision_level = original_precision_level
        self.reduced_precision_level = reduced_precision_level

        # Experiment related parameter
        self.accuracy_test = accuracy_test
        self.job_template = job_template
        self.vault = vault
        self.analysis_variables = [v for v in self.vault.variables if v.id is not None and v.is_used][:]
        self.experiment_name = experiment_name

        # In case of starting from a checkpoint
        self.analysis_status = analysis_status

        # Name of the output file
        self.output_filename = output_filename

        # The tree job structure
        self.binary_tree = None

        # Used to give an incremental ID to jobs  (for visualization)
        self.counter = Counter()

    def setup(self, id_reduced_precision, forced_ids, id_banned_var):
        """
        This method sets up the experiment driver in order to start with the experiment.
        """
        from AutoRPE.UtilsWorkflow.Job import Job
        from AutoRPE.UtilsWorkflow.BinaryTree import BinaryTree
        print("Starting analysis with %i variables" % len(id_reduced_precision))

        # Create the root job of the search
        # The first set will include all the variables
        root_job = Job(id_reduced_precision=[ids for ids in id_reduced_precision if ids not in id_banned_var],
                       forced_ids=[ids for ids in forced_ids if ids not in id_banned_var],
                       analysis_variables=self.analysis_variables,
                       banned_variables=id_banned_var,
                       reduced_precision_level=self.reduced_precision_level,
                       communicator=self.communicator,
                       vault=self.vault,
                       template=self.job_template,
                       local_folder=self.local_folder,
                       analysis_status=self.analysis_status,
                       result_filename=self.accuracy_test.filename_to_evaluate,
                       counter=self.counter)
        # Defining it's level to 0
        root_job.level = 0
        # Initialize the Tree with the root job
        binary_tree = BinaryTree(root_job, self.accuracy_test, local_folder=self.local_folder)


        # Save the experiment driver in the class object
        self.binary_tree = binary_tree

    def root_job_succeeded(self):
        """Return true once the root node succeeded"""
        # In case the root of the tree fails, raise an error
        if self.binary_tree.root.status == "FAILED":
            raise AssertionError("Whole set job ended with a failed result. Should check what happened.")
        # The status of the root will be SUSPENDED until the entire tree has been checked
        return self.binary_tree.root.status == "SUCCESS"

    def recover_checkpoint(self):
        import pickle as pkl
        binary_tree = pkl.load(open(self.checkpoint_name, "rb"))
        binary_tree.accuracy_test.communicator = self.communicator
        all_jobs = binary_tree.all() + binary_tree.disinherited
        for job in all_jobs:
            job.communicator = self.communicator
            job.vault = self.vault
            job.template = self.job_template
            job.local_folder = self.local_folder
        job_with_no_parent = [job for job in all_jobs if job.parent is None and job.level == 0]
        root = job_with_no_parent[0]
        root.vault = self.vault
        return binary_tree

    def initial_check(self, forced_id=[], banned_id=[]):
        from AutoRPE.UtilsWorkflow.Job import Job
        import time
        # Make a original-precision run to be sure that the accuracy test works as expected
        for var in self.analysis_variables:
            var.precision = self.original_precision_level

        check_job = Job(id_reduced_precision=[],
                        forced_ids=forced_id,
                        analysis_variables=self.analysis_variables,
                        banned_variables=banned_id,
                        reduced_precision_level=self.reduced_precision_level,
                        communicator=self.communicator,
                        vault=self.vault,
                        template=self.job_template,
                        result_filename=self.accuracy_test.filename_to_evaluate,
                        local_folder=self.local_folder,
                        analysis_status=self.analysis_status,
                        counter=0
                        )
        # Submit job and wait until it finishes
        job_status = check_job.run_job()
        while job_status not in ["COMPLETED", "FAILED"]:
            time.sleep(5)
            job_status = check_job.remote_status

        # Check that the job ran successfully. If the results are unclear, we re-run the simulation
        # until we get either SUCCES or FAIL
        result = check_job.get_result(self.accuracy_test)
        if result == 'UNCLEAR':
            while result not in ["SUCCESS", "FAIL"]:
                if check_job.rerun_id >= check_job.max_rerun_retrials:
                    result = "FAIL"
                    break
                # Update re-run id
                check_job.rerun_id += 1
                job_status = "TO_SUBMIT"
                job_status = check_job.rerun_job()
                while job_status not in ["COMPLETED", "FAILED"]:
                    time.sleep(5)
                    job_status = check_job.remote_status

                result = check_job.get_result(self.accuracy_test)

        if result == 'SUCCESS':
            print("Basic test was successful, continuing with the analysis")
        elif result == 'FAIL':
            raise AssertionError("Basic simulation to check that the accuracy test works properly didn't pass")
        else:
            raise AssertionError("Couldn't find needed files. An error occurred.")


    def binary_tree_search(self, id_forced_var=[], id_banned_var=[]):
        # ID of variables to analyze
        id_reduced_precision = [v.id for v in self.analysis_variables]

        # Create the root job and fill the BinaryTree class
        self.setup(id_reduced_precision, id_forced_var, id_banned_var)

        # Use a signal catcher to handle experiment pause
        killer = GracefulKiller()
        # Run the whole analysis until the root job succeed

        # Run until all the jobs have finished
        while not self.root_job_succeeded():
            # Loop through the jobs in the queue and take actions if required
            step_changes = self.binary_tree.step()

            # In case there hasn't been any change, this prevents the script of polling queue system too much
            if not step_changes:
                time.sleep(10.0)

            # If there was a signal during this loop:
            if killer.kill_now:
                print("Exiting...")
                exit(0)

        return self.binary_tree.root

    def print_root_configuration(self):
        # Sort and keep only unique values
        line_format = "%5i ! %20s %25s %20s %5s\n"
        # set final variable precision
        for var in self.analysis_variables:
            if var.id not in self.binary_tree.root.banned_variables:
                var.precision = 23

        with open(self.output_filename, "w") as output_file:
            # Add header
            output_file.write("#   ID " + " " * 5 +
                              "" +
                              " " * 13 +
                              "variable name" + " " * 11 +
                              "subprogram name" + " " * 9 +
                              "module name" + " " * 3 +
                              "variable precision" + "\n"
                              + 100 * "#" + "\n")
            # Put the var in ascending id order
            self.analysis_variables.sort(key=lambda x: x.id)
            # Print the variables to file
            for var in self.analysis_variables:
                output_file.write(line_format %
                                  (var.id, var.name, var.procedure.name, var.procedure.module.name, var.precision))

    def update_banned_variables(self):
        line_format = "%5i ! %20s %25s %20s %5s\n"
        with open("banned_variables_newtxt", "w") as output_file:
            # Add header
            output_file.write("#   ID " + " " * 5 +
                              "" +
                              " " * 13 +
                              "variable name" + " " * 11 +
                              "subprogram name" + " " * 9 +
                              "module name" + " " * 3 +
                              "variable precision" + "\n"
                              + 100 * "#" + "\n")
            # Put the var in ascending id order
            self.analysis_variables.sort(key=lambda x: x.id)
            # Print the variables to file
            for var in self.analysis_variables:
                if var.precision == 52:
                    output_file.write(line_format %
                                      (var.id, var.name, var.procedure.name, var.procedure.module.name, var.precision))
