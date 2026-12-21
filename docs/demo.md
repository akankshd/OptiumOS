# 60-second demo

**0:00 The problem.** Open the [report](https://akankshd.github.io/OptiumOS/). "This ChromeOS kernel
started from Linux 6.6. Bugs keep getting fixed in mainline, and not all of those fixes make it
back. Each line here is a Bluetooth fix that has not arrived."

**0:15 One fix.** Open the top result. "It is ranked first because it has a CVE, the author asked
for a backport, and it merges cleanly. This is the score, and this is the command to pick it."

**0:25 A conflict.** Go back, set Status to Conflict, and open one. "This one does not merge. Here
are the lines that clash, and earlier fixes that may be needed first."

**0:35 Does it work?** Open Replay test. "I rewound the kernel to 25 past dates and compared the
list with what was really backported later. In the top 10, about 80% were, against 73% for simply
trusting the stable tag."

**0:50 The honest part.** Scroll to the limits. "Almost all of those backports came from bulk stable
merges, so the lead is real but modest. That is why the baselines are on the page."
