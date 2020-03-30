# Find AutoRPE path
AutoRPE_path=$(dirname $( readlink -f ${BASH_SOURCE} ) )

# The path that should be added to the python path
to_python_path=$( dirname ${AutoRPE_path} )

# Binary path
bin_path=${AutoRPE_path}/bin

export PATH=${PATH}:${bin_path}
export PYTHONPATH=${PYTHONPATH}:${to_python_path}
