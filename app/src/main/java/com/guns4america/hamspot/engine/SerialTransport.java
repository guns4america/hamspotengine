// SPDX-License-Identifier: GPL-3.0-or-later
package com.guns4america.hamspot.engine;

import java.io.IOException;

/** Byte stream below the existing CHIRP frame authorization boundary. */
interface SerialTransport extends AutoCloseable {
    String name();
    boolean supportsUpload();
    boolean hasHardwareControlLines();
    int read(byte[] destination, int timeoutMs) throws IOException;
    void write(byte[] source, int timeoutMs) throws IOException;
    void setParameters(int baud, int bits, int stopBits, int parity) throws IOException;
    void setDTR(boolean value) throws IOException;
    void setRTS(boolean value) throws IOException;
    void purgeHwBuffers(boolean write, boolean read) throws IOException;
    @Override void close() throws IOException;
}
