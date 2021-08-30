# Python structure to control the submission and status of a remote job with few other capabilities.


class RemoteManager:
    def __init__(self, analysis_set,
                 forced_variables,
                 reduced_precision_level,
                 communicator,
                 vault,
                 template,
                 result_filename,
                 counter):
        self.vault = vault
        self.analysis_set = analysis_set
        self.forced_variables = [] if not forced_variables else forced_variables[:]
        self.incremental_id = counter.up() if counter else 0
        self.communicator = communicator
        self.job_name = "%i-Test%i" % (self.incremental_id, self.hash)
        self.remote_scratch = self.communicator.remote_scratch
        self.remote_logdir = "%s/LOGS" % self.remote_scratch
        self.remote_namelist_dir = "%s/Namelists" % self.remote_logdir
        self.remote_rundir = "%s/Test%i" % (self.remote_scratch, self.hash)

        self.remote_jobscript_path = "%s/test_%i.cmd" % (self.remote_logdir, self.hash)
        self.remote_namelist = "%s/test_namelist_%i" % (self.remote_namelist_dir, self.hash)
        self.local_namelist = "NewWorlds/namelist_precisions"

        self.template = template
        self.result_filename = result_filename
        # parameters to replace:
        self.parameters = {"JOBNAME": self.job_name,
                           "RUNDIR": self.remote_rundir,
                           "LOGDIR": self.remote_logdir,
                           "NAMELIST_PATH": self.remote_namelist,
                           "NUMPROC": "48"
                           }

        self.jobscript = self.generate_jobscript()

        self.elapsed_time = None
        self.job_id = None
        self._result = None

        self.reduced_precision_level = reduced_precision_level

        # The default status is PENDING
        self._status = "PENDING"

    @property
    def variable_set(self):
        if self.forced_variables:
            return self.analysis_set + self.forced_variables
        else:
            return self.analysis_set

    @property
    def hash(self):
        """
            Given a list of integers corresponding to variable ids, it generates a unique hash that identifies it
        """
        import sys
        _list = list(sorted(self.variable_set))
        val = (sys.maxsize + 1) * 2
        return hash(tuple(_list)) + val

    def variables(self):
        return [self.vault.get_variable_by_id(_x) for _x in set(self.variable_set)]

    @property
    def remote_status(self):
        _status, _time = self.job_status()
        _status = _status.strip()
        return _status

    @property
    def status(self):
        return self._status

    @status.setter
    def status(self, new_value):
        possible_status = ["PENDING", "RUNNING", "ASSERTION_PENDING", "SUCCESS", "FAILED", "SUSPENDED"]
        # The list of possible status shall cover all the possible situations in which a job can be found.
        # PENDING: The job has been created and ready to be launched.
        # A PENDING JOB CAN ONLY HAVE SUSPENDED ANCESTORS AND SUCCESS OR FAILED DESCENDANTS
        # RUNNING: The job is RUNNING.
        # A RUNNING JOB CAN ONLY HAVE SUSPENDED ANCESTORS AND SUCCESS OR FAILED DESCENDANTS.
        # SUCCESS: A job that has been completed with successful results and asserted.
        # A SUCCESS job can not have both descendants FAILED
        # FAILED: A job that has been completed with unsuccessful results and that can not be
        # split ( Already was or a single variable set).
        # SUSPENDED: A job that has been completed with unsuccessful results that has been split and depends on the
        # results of descendant jobs.
        # SUSPENDED ancestors must be SUSPENDED.
        # At least one direct descendant should be different from FAILED or COMPLETED
        if new_value in possible_status:
            self._status = new_value
        else:
            raise AssertionError("Unknown status")

    def generate_jobscript(self):
        """
        Replaces a list of parameters from a provided dictionary in a job template.
        Inputs:
             - template (str): A text job with has some parameters between %% (i.e. %USERNAME%) which will be replaced.
             - parameters (dictionary): A dictionary including keys and values.
        Returns:
             - job (str): text corresponding to a job that can be submited to the compute nodes.
        """
        with open(self.template) as f:
            job = f.read()
            for parameter, value in self.parameters.items():
                job = job.replace("%%%s%%" % parameter, value)
        return job

    def check_if_result_already_exists(self):
        self.update_parameters()
        result_path = "%s/%s" % (self.remote_rundir, self.result_filename)
        job_id_filename = "%s/job_id.txt" % self.remote_rundir
        try:
            self.communicator.sftp.open(result_path)
            # Recovering job_id to later check its status
            self.job_id = self.communicator.sftp.open(job_id_filename).read().decode().strip()
            return True
        except IOError:
            return False

    def check_if_already_submitted(self):
        self.update_parameters()
        try:
            command = 'squeue --format="%i %j"'
            stdin, stdout, stderr = self.communicator.execute(command)

            output = stdout.read().decode()
            lines = output.split("\n")
            if len(lines) > 1:
                jobs_in_remote_queue = lines[1:]
                for line in jobs_in_remote_queue:
                    if line.strip():
                        job_id, job_name = line.split()
                        if job_name == self.job_name:
                            return job_id

        except IOError:
            return None
        return None

    def generate_namelist(self):
        """
        It takes a list of variable ids and generates a RPE namelist which sets the variables's precision to
        the reduced precision level provided as argument.

        """
        from os.path import abspath
        # Get the complete list of variables contained in the vault whose precision can be modified
        variables = [v for v in self.vault.variables if v.mutable]

        # Loop over all the variables:
        # If he id is in the list of variables, set the precision to the provided one.
        # Otherwise, set it to double precision (52 significant bits )
        for index, v in enumerate(variables):
            if v.id in self.variable_set:
                v.precision = self.reduced_precision_level
            else:
                v.precision = 52

        # Get the mutable variables (they can only be of rpe type) and sort in ascending ID order
        variables.sort(key=lambda x: x.id)
        line_text = "emulator_variable_precisions(%d) = %d\t! Variable:%24s\tRoutine:%22s\tModule:%16s\n"
        with open(self.local_namelist, "w") as namelist:
            namelist.write("! namelist variable precisions\n&precisions\n")
            for var in variables:
                # if var.precision == 52 and exclude_double_precision:
                #     continue
                # if var.precision is None:
                #     continue
                namelist.write(
                    line_text % (var.id, var.precision, var.name, var.procedure.name, var.procedure.module.name))
            namelist.write("/\n")
        print("\nNamelist written to " + abspath(self.local_namelist))

    def run_job(self, force=False):
        # Submit the job if force is true or the results are not present yet
        if force or not self.check_if_result_already_exists():
            self.update_parameters()
            # Generate namelist
            self.generate_namelist()
            # Put it in the remote system
            self.communicator.put(self.local_namelist, self.remote_namelist)
            # Check if the job is already in the queue
            job_id = self.check_if_already_submitted()
            if job_id:
                # Set the got from the remote
                self.job_id = job_id
                print("Job %i was already in queue with job_id %s" % (self.hash, self.job_id))
            else:
                # The job has not been submitted yet
                self.job_id = self.submit_job()
                print("Job %i successfully submitted to the remote machine with job_id %s" % (self.hash, self.job_id))

        else:
            return

    def submit_job(self):
        """
        Saves a job (text) to a file in the remote machine and submits it to the scheduler.
        """
        import re
        # Creates a new text file in the remote machine and saves the job into it.
        with self.communicator.sftp.file(self.remote_jobscript_path, "w") as jobscript:
            jobscript.write(self.jobscript)

        # Defining the scheduler submit command
        # TODO: To use this tool with other schedulers, it might be convenient to define it somewhere else.
        scheduler_submit_command = "sbatch"

        # Defining the command to submit the job
        command = "%s %s" % (scheduler_submit_command, self.remote_jobscript_path)

        # Executing the command using the communicator
        stdin, stdout, stderr = self.communicator.execute(command)
        output = str(stdout.read())

        # Read the job id of the submitted job
        job_id_pattern = "Submitted batch job +([0-9]+)"
        job_id = re.search(job_id_pattern, output).group(1)

        # Return job id
        return job_id

    def job_status(self):
        """
        Given a job id, it returns the status of the job in the remote machine.
        """
        # Defining the scheduler status command
        # TODO: To use this tool with other schedulers, it might be convenient to define it somewhere else.
        scheduler_status_command = 'sacct  --format="State,Elapsed"'

        # Defining the command that will be sent to the remote machine
        command = '%s --job %s' % (scheduler_status_command, self.job_id)

        # Executing the command using the communicator
        stdin, stdout, stderr = self.communicator.execute(command)

        # Read status and time in the output received.
        output = stdout.read().decode()
        try:
            split_output = output.split("\n")[2].split()
            status = split_output[0]
            time = split_output[1]
        except IndexError:
            status = "PENDING"
            time = "00:00"
        # Return status and time
        return status, time

    def update_parameters(self):
        from os.path import isdir
        from os import mkdir
        self.remote_rundir = "%s/Test%i" % (self.remote_scratch, self.hash)
        self.job_name = "%i-Test%i" % (self.incremental_id, self.hash)

        self.remote_jobscript_path = "%s/Test%i.cmd" % (self.remote_logdir, self.hash)
        self.remote_namelist = "%s/namelist_%i" % (self.remote_namelist_dir, self.hash)
        namelist_folder = "PrecisionNamelists"
        # TODO: Put it in a better place
        if not isdir(namelist_folder):
            mkdir(namelist_folder)
        self.local_namelist = "%s/namelist_precisions_%i" % (namelist_folder, self.hash)

        # Set of parameters that will be replaced in the job script:
        self.parameters = {"JOBNAME": self.job_name,
                           "RUNDIR": self.remote_rundir,
                           "LOGDIR": self.remote_logdir,
                           "NAMELIST_PATH": self.remote_namelist,
                           "NUMPROC": "48"
                           }
        self.jobscript = self.generate_jobscript()
