#!/bin/sh
# Run every OCS scenario in mix/ocs/ and print its recovery report.
# Run from the simulation/ directory, inside the Docker image:
#   docker run --rm -v "$PWD/High-Precision-Congestion-Control":/hpcc hpcc-ns3 ./run_ocs_tests.sh [scenario ...]
set -e
./waf build > /dev/null
mkdir -p mix/ocs/out
scenarios="$*"
[ -n "$scenarios" ] || scenarios=$(ls mix/ocs/config_*.txt | sed 's|.*/config_||; s|\.txt$||')
for s in $scenarios; do
	echo "################ $s"
	./waf --run "scratch/third mix/ocs/config_$s.txt" > "mix/ocs/out/${s}_run.log" 2>&1 || { echo "FAILED, see mix/ocs/out/${s}_run.log"; tail -5 "mix/ocs/out/${s}_run.log"; continue; }
	python ../analysis/ocs_recovery_report.py "mix/ocs/out/${s}_events.txt" > "mix/ocs/out/${s}_report.txt"
	cat "mix/ocs/out/${s}_report.txt"
	echo "flows completed: $(wc -l < mix/ocs/out/${s}_fct.txt)"
done
