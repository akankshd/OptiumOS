# Manual check of 20 finder decisions

Status: **first pass by the AI coding agent, awaiting Akanksh's review.** These are not yet
human-checked.

Target: `chromeos-6.6` at `537169c8d79e`. The first 5 kept fixes are the top of the ranking.
The other 15 are a random sample (fixed seed). Two "same patch-id" cases were included on purpose.

How each one was checked, without using the finder's own code:

1. Search every target commit message for the fix's hash.
2. Search every target commit subject for the fix's subject.
3. Compare the lines the fix adds and removes with the target's current files.

## Kept: the target should be missing these

| Commit | Subject | Hash or subject in target | Added lines present | Verdict |
|---|---|---|---|---|
| `cc0b0a62cbde` | RFCOMM: Fix slab-use-after-free in rfcomm_dev_add() | none | 3 of 6 | Correct |
| `645ee6b176c9` | hci_vhci: Pin module for debugfs file operations | none | 4 of 4 | Correct, see note |
| `381a0925c556` | hci_sock: Serialize dead-device detachment | none | 0 of 2 | Correct |
| `08e90633377f` | RFCOMM: Fix NULL tty_dev dereference in rfcomm_dev_shutdown | none | 0 of 1 | Correct |
| `f4845ab191a4` | hci_core: Serialize ACL scheduling with channel deletion | none | 4 of 4 | Correct, see note |
| `1c12c3117639` | btusb: Fix UAF of btusb_data by rx_work | none | 1 of 6 | Correct |
| `0434cd10518c` | MSFT: Protect the event prefix with hdev->lock | none | 11 of 15 | Correct, see note |
| `40eb4b18ad16` | btintel: fix buffer over-read in btintel_hw_error() | none | 0 of 2 | Correct |
| `cfb192390bb8` | btusb: fix wakeup irq devres lifetime | none | 0 of 7 | Correct |
| `42de40abe25d` | hci_conn: fix the SCO setup context lifetime | none | 3 of 10 | Correct |
| `eeca795cec6d` | hci_qca: fix use-after-free in ibs debugfs files | none | 0 of 4 | Correct |
| `8f59d17b18a7` | RFCOMM: pull credit byte with skb_pull_data() | none | 0 of 3 | Correct |

Note: a line counts as present if it appears anywhere in the same file. The lines involved here
are common ones such as `.owner = THIS_MODULE` and `hci_dev_lock(hdev);`. For `645ee6b176c9` and
`f4845ab191a4` the patches were read, and the functions they change do not have those lines.
For `0434cd10518c` the 3 lines it removes are all still in the target.

## Dropped: the target should have these, or not need them

| Commit | Subject | Reason given | Evidence | Verdict |
|---|---|---|---|---|
| `862c62810856` | Fix use-after-free in l2cap_sock_cleanup_listen() | already there as `6077d16b5c0f` | hash and subject found | Correct |
| `f7b94bdc1ec1` | af_bluetooth: Fix deadlock | already there as `64be3c615488` | hash and subject found | Correct |
| `a97de7bff13b` | RFCOMM: Fix not validating setsockopt user input | already there as `4ea65e2095e9` | hash and subject found | Correct |
| `55abbd148dfb` | hci_core: Fix calling mgmt_device_connected | same patch-id as `fbc8cf85f6cc` | subject found, removed lines are gone | Correct |
| `631c8682c3b8` | L2CAP: Fix not checking l2cap_chan security level | same patch-id as `c331a616a0b1` | subject found, 8 of 8 added lines present | Correct |
| `060fa7592bdc` | btnxpuart: Validate the FW dump header length | bug `998e447f443f` is not in the target | removed lines are not in the target | Correct |
| `937363063afd` | btintel_pcie: remove duplicate BTINTEL_PCIE_MAGIC_NUM definition | bug `6ed83047389c` is not in the target | removed line is not in the target | Correct |
| `2bf6b9baca93` | hci_aml: validate firmware segment lengths | bug `37bac77e4649` is not in the target | removed lines are not in the target | Correct |

20 of 20 look correct. A sample this small cannot rule out rarer mistakes.
