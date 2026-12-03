# Demo script (about 5 minutes)

1. `make run`, open http://localhost:8000, choose **centrepiece**, press **Load simulated scenario**.
2. **Decisions:** open a HOLD. Show the probability, its range, evidence quality, and which evidence was used, collapsed (shared upstream) or rejected. Press **Verify independently**: every check passes, and the ablation shows which source decided it.
3. **Sources & trust:** a source silently broke on day 4. Show it quarantined within hours, with the confidence number, and restored only after day 8 when it passed a re-test.
4. **Outcome ledger:** explain why blocked cases have unknown labels and how random audits plus inverse-propensity weights keep learning honest.
5. **Failure attribution:** open a wrong decision and show which evidence it hinged on (not which source is broken: the probes find that).
6. **Learning & preview:** show the decision diff, then press **Try an update through the gate** and explain why it was rejected (or accepted).
7. **Integrity:** sign a checkpoint. In a terminal, change one row of the chain and run `make verify` to show detection.
8. Show `experiments/results/results_table.md` and say plainly that it is synthetic.
