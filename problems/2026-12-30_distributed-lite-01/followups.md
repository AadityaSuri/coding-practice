# Design follow-ups (ungraded)

Discussed in a short live interview once you've solved the problem (press `a` in the TUI).

1. Every client library embeds its own copy of this router. How do clients learn about a membership change, and what goes wrong for reads and writes while half the fleet still routes with the old ring?
2. A LEAVE moves a node's keys to its successors. If 30% of the cluster's traffic hits a handful of hot keys, how do weights and vnodes help or fail to help, and what would you add to the routing layer?
3. Your replica sets pick distinct nodes, but two cache nodes in the same rack can fail together. How would you change the walk to spread replicas across racks or zones, and what does that do to how many keys move on a JOIN?
4. The move counts only say how many keys change owner. How would you actually migrate the data for those keys without serving misses or stale blobs during the rebalance?
