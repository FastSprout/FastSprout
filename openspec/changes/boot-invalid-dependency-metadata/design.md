# Design

During graph discovery, convert the packaging parser's invalid-requirement error into a FastSprout error. Include the distribution name and invalid requirement, and preserve the original exception as its cause. Graph discovery completes before module activation.
