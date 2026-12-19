"""Synthetic MCA Semester I demonstration catalog. Not live university records."""

SUBJECTS = [
    ("24M11CA111", "Data Structure Using C", "DS"),
    ("24M11CA112", "Data Base Management Systems", "DBMS"),
    ("24M11CA113", "Object Oriented Programming using JAVA", "JAVA"),
    ("24M11CA114", "Machine Learning", "ML"),
    ("24M11CA115", "Computer System Architecture", "CSA"),
]

TEACHERS = [
    ("teacher01@demo.example", "Demo Faculty DS", 0),
    ("teacher02@demo.example", "Demo Faculty DBMS", 1),
    ("teacher03@demo.example", "Demo Faculty Java", 2),
    ("teacher04@demo.example", "Demo Faculty ML", 3),
    ("teacher05@demo.example", "Demo Faculty CSA", 4),
]

STUDENT_NAMES = [
    "Aanya Mehra",
    "Rohan Kapoor",
    "Isha Nair",
    "Kabir Malhotra",
    "Diya Sharma",
    "Arjun Patel",
    "Meera Joshi",
    "Vihaan Reddy",
    "Sana Qureshi",
    "Neil Banerjee",
    "Priya Iyer",
    "Aditya Rao",
    "Tara Singh",
    "Kunal Desai",
    "Ananya Ghosh",
    "Harsh Vardhan",
    "Nisha Kulkarni",
    "Yash Verma",
    "Ritika Bose",
    "Samar Khan",
]

# text, options[4], correct_index 0-3, topic, difficulty
QUESTIONS: dict[str, list[tuple[str, list[str], int, str, str]]] = {
    "24M11CA111": [
        ("Which data structure follows Last-In, First-Out order?", ["Queue", "Stack", "Binary heap", "Hash table"], 1, "Stacks", "Easy"),
        ("A circular queue avoids the false-full condition of a linear queue by:", ["Storing pointers in the heap", "Using modulo arithmetic on the rear index", "Sorting elements after every enqueue", "Forbidding dequeue"], 1, "Queues", "Medium"),
        ("The average-case time complexity of binary search on a sorted array is:", ["O(1)", "O(n)", "O(log n)", "O(n log n)"], 2, "Searching", "Easy"),
        ("A singly linked list is preferable to an array when the program must:", ["Access the k-th element in O(1) time", "Insert at an arbitrary position without shifting", "Use contiguous cache-friendly storage", "Compute length in O(1) without extra fields"], 1, "Linked lists", "Medium"),
        ("In a binary search tree, an in-order traversal visits nodes in:", ["Level order", "Sorted key order", "Random order", "Post-order only"], 1, "Trees", "Easy"),
        ("The worst-case time complexity of QuickSort occurs when the pivot is:", ["Always the median", "Always an extreme element", "Chosen uniformly at random", "The middle index of a shuffled array"], 1, "Sorting", "Medium"),
        ("A pointer in C holds:", ["The name of a variable", "The address of an object of the declared type", "The sizeof the pointed type only", "A copy of the entire array"], 1, "Pointers", "Easy"),
        ("Breadth-first search on an unweighted graph finds a shortest path because it:", ["Always uses a stack", "Expands nodes in increasing distance from the source", "Sorts edges by weight", "Marks nodes only after backtracking"], 1, "Graphs", "Medium"),
        ("If a complete binary tree has n nodes, its height is:", ["Θ(n)", "Θ(log n)", "Θ(n log n)", "Θ(1)"], 1, "Trees", "Medium"),
        ("Merge sort is stable and has worst-case complexity:", ["O(n)", "O(n log n)", "O(n²)", "O(log n)"], 1, "Sorting", "Easy"),
    ],
    "24M11CA112": [
        ("A PRIMARY KEY constraint requires that the column is:", ["Nullable and unique", "Unique and not null", "Indexed only in memory", "Always a string"], 1, "Keys", "Easy"),
        ("A FOREIGN KEY references:", ["Any unique column in the same table only", "A candidate key of another table", "The database file name", "A view definition"], 1, "Keys", "Easy"),
        ("Which JOIN returns unmatched rows from the left table with NULLs on the right?", ["INNER JOIN", "LEFT OUTER JOIN", "CROSS JOIN", "NATURAL JOIN that is inner"], 1, "SQL", "Medium"),
        ("Third normal form forbids:", ["Composite keys", "Transitive dependence of a non-key attribute on the key", "Foreign keys", "NULL values"], 1, "Normalization", "Medium"),
        ("ACID durability means that after a commit:", ["Locks remain held forever", "Changes survive a subsequent crash", "Reads see uncommitted data", "Indexes are dropped"], 1, "Transactions", "Easy"),
        ("A clustered index in a typical relational engine:", ["Stores the table rows in index order", "Never affects physical layout", "Is identical to a hash function", "Can exist only on TEXT columns"], 0, "Indexing", "Medium"),
        ("SELECT COUNT(*) FROM T WHERE x IS NULL counts:", ["No rows, because NULL never matches", "Rows whose x is unknown/NULL", "Distinct x values", "Only primary-key rows"], 1, "SQL", "Medium"),
        ("Lost updates are reduced by:", ["Reading uncommitted rows", "Proper isolation and locking or versioning", "Dropping primary keys", "Denormalizing every table"], 1, "Transactions", "Hard"),
        ("A covering index can answer a query without visiting the heap because:", ["It contains every column the query needs", "It stores the SQL text", "It disables the optimizer", "It is always a bitmap"], 0, "Indexing", "Hard"),
        ("ON DELETE CASCADE on a foreign key:", ["Deletes the parent when a child is deleted", "Deletes matching child rows when the parent is deleted", "Prevents all deletes", "Converts the child into a view"], 1, "Keys", "Easy"),
    ],
    "24M11CA113": [
        ("In Java, a class can extend:", ["Any number of classes", "At most one class", "Only interfaces", "Only abstract records"], 1, "Classes", "Easy"),
        ("An interface in Java 8+ may contain:", ["Instance fields that are not static", "Default and static methods in addition to abstracts", "Constructors with parameters", "A single private class only"], 1, "Interfaces", "Medium"),
        ("Polymorphism via overriding means:", ["The compiler erases all types", "A subclass method is selected using the runtime type", "All methods become static", "Garbage collection is disabled"], 1, "Polymorphism", "Easy"),
        ("Checked exceptions in Java must be:", ["Ignored by the compiler", "Declared or caught if they can be thrown", "Always Error subclasses", "Thrown only from main"], 1, "Exceptions", "Medium"),
        ("ArrayList is part of which package?", ["java.io", "java.util", "java.net", "javax.sql"], 1, "Collections", "Easy"),
        ("The JVM loads classes using:", ["The operating-system scheduler only", "Class loaders that locate bytecode", "The C preprocessor", "A SQL catalog"], 1, "JVM", "Medium"),
        ("equals() should be overridden together with:", ["wait()", "hashCode()", "notifyAll()", "clone() only"], 1, "Objects", "Medium"),
        ("A finally block runs:", ["Only when an exception is thrown", "After try, whether or not an exception occurred, unless the JVM exits", "Before the try body", "Only in abstract classes"], 1, "Exceptions", "Easy"),
        ("Autoboxing converts:", ["A primitive to the corresponding wrapper object", "A thread to a process", "Bytecode to machine code", "A package to a module"], 0, "Types", "Easy"),
        ("String objects in Java are:", ["Mutable character buffers", "Immutable sequences of characters", "Always stored on the stack", "Identical to StringBuilder"], 1, "Classes", "Easy"),
    ],
    "24M11CA114": [
        ("Supervised learning trains on examples that include:", ["Only unlabeled density", "Input features and known target labels", "A reward signal with no features", "Random noise without data"], 1, "Supervised learning", "Easy"),
        ("A classification model predicts:", ["A continuous real number only", "A discrete class label", "The learning rate", "The number of clusters k"], 1, "Classification", "Easy"),
        ("Linear regression estimates:", ["A discrete class", "A real-valued target from features", "The number of principal components", "A confusion matrix"], 1, "Regression", "Easy"),
        ("Overfitting typically appears as:", ["High training error and high test error", "Low training error and much higher test error", "Identical train and test loss of zero on new domains", "A smaller model than the data requires"], 1, "Evaluation", "Medium"),
        ("A train/test split should be performed:", ["After fitting preprocessors on the full dataset", "Before fitting models and scalers on training data only", "Only when n < 10", "After reporting test accuracy"], 1, "Evaluation", "Medium"),
        ("Precision is:", ["TP / (TP + FP)", "TP / (TP + FN)", "TN / (TN + FP)", "(TP + TN) / n"], 0, "Metrics", "Medium"),
        ("Recall is:", ["TP / (TP + FN)", "TP / (TP + FP)", "FP / (FP + TN)", "Accuracy on the training set"], 0, "Metrics", "Medium"),
        ("k-means is primarily used for:", ["Labeled classification", "Unsupervised partitioning into k groups", "Time-series forecasting with ARIMA", "Density estimation with kernels only"], 1, "Clustering", "Easy"),
        ("PCA finds directions of:", ["Minimum reconstruction error among linear projections of maximum variance", "Maximum classification margin", "Minimum k in k-means", "Maximum tree depth"], 0, "Dimensionality", "Hard"),
        ("An F1 score is the harmonic mean of:", ["Accuracy and specificity", "Precision and recall", "Bias and variance", "AUC and log-loss"], 1, "Metrics", "Easy"),
    ],
    "24M11CA115": [
        ("The instruction cycle of a simple CPU is:", ["Fetch, decode, execute", "Compile, link, load", "Hash, sort, merge", "Sample, hold, convert"], 0, "CPU", "Easy"),
        ("A program counter holds:", ["The last ALU result", "The address of the next instruction", "The stack size", "The cache associativity"], 1, "Registers", "Easy"),
        ("Cache memory sits between:", ["The disk and the printer", "The CPU and main memory to hide DRAM latency", "Two network cards", "The BIOS and the GPU only"], 1, "Memory", "Easy"),
        ("Spatial locality means a program tends to access:", ["Addresses far apart at random", "Nearby addresses in a short interval", "Only ROM", "I/O ports exclusively"], 1, "Memory", "Medium"),
        ("Pipelining improves throughput by:", ["Executing several instruction stages in overlapping fashion", "Removing the program counter", "Storing the OS in registers", "Disabling interrupts forever"], 0, "Pipelining", "Medium"),
        ("Immediate addressing places the operand:", ["In a memory location named by a pointer", "Inside the instruction itself", "Only in a cache tag", "On a disk block"], 1, "Addressing", "Easy"),
        ("A write-back cache writes to memory:", ["On every store immediately", "When a dirty line is evicted", "Never", "Only during interrupts"], 1, "Cache", "Hard"),
        ("The control unit's role is to:", ["Store all user files", "Generate signals that sequence datapath operations", "Replace the ALU", "Virtualize the disk only"], 1, "CPU", "Medium"),
        ("Virtual memory maps:", ["Ports to MAC addresses", "Virtual addresses to physical frames", "Registers to cache tags only", "Pixels to instructions"], 1, "Memory", "Medium"),
        ("A hazard in a pipeline is:", ["A condition that prevents the next instruction from executing in its designated cycle", "A failed disk seek", "An unused opcode", "A compiler warning"], 0, "Pipelining", "Hard"),
    ],
}

EXAM_TITLES = {
    "24M11CA111": ("Data Structures — Completed Quiz", "Data Structures — Upcoming Quiz"),
    "24M11CA112": ("DBMS — Completed Quiz", "DBMS — Upcoming Quiz"),
    "24M11CA113": ("Java — Completed Quiz", "Java — Upcoming Quiz"),
    "24M11CA114": ("Machine Learning — Completed Quiz", "Machine Learning — Upcoming Quiz"),
    "24M11CA115": ("Computer System Architecture — Completed Quiz", "Computer System Architecture — Upcoming Quiz"),
}

RELEASE_COMPLETED = {
    "24M11CA111": True,
    "24M11CA112": True,
    "24M11CA113": True,
    "24M11CA114": False,
    "24M11CA115": False,
}

SCORE_CORRECT = [
    [5, 4, 3, 2],
    [4, 5, 2, 3],
    [3, 4, 5, 2],
    [5, 3, 4, 2],
    [2, 5, 3, 4],
]
