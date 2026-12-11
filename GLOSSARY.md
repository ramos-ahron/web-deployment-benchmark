# Benchmark glossary

## Language

**Run**:
One load test of one deployment at one load level and repetition. It is the unit of analysis.
_Avoid_: trial

**Excluded run**:
A run left out of the results because it did not complete as planned. HTTP errors alone do not exclude a run.
_Avoid_: invalid run, dropped run

**Final run set**:
The 45 runs listed for the final campaign. The published results come from these and no others.
_Avoid_: final matrix, pilot runs
