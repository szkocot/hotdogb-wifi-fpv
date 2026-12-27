package com.hotdogb.fpv;

import android.app.Activity;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.provider.OpenableColumns;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.opengl.EGL14;
import android.opengl.EGLConfig;
import android.opengl.EGLContext;
import android.opengl.EGLDisplay;
import android.opengl.EGLExt;
import android.opengl.EGLSurface;
import android.opengl.GLES20;
import android.opengl.GLSurfaceView;
import android.os.Bundle;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicInteger;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

import javax.microedition.khronos.egl.EGL10;
import javax.microedition.khronos.opengles.GL10;

// Offline-only viewer for a user-selected capture decoded by the bundled native process over loopback.
// Protocol (little endian): "FPV1" w h seq + w*h RGBA (w 0 = no signal) | "FPV2" w h seq y0 y1 + rows y0..y1 |
// "FPVS" len 0 0 + status text. No RF tuning in the unverified hotdogb port.
// Tap the picture: show/hide the status line and the buttons. OPEN: choose an offline capture. REC: DVR (Movies/HotdogbFPV).
//
// Lowest latency: OpenGL with swap interval 0, so the buffer queue keeps only the newest picture and the
// display takes it at its next refresh (a Canvas SurfaceView queued every strip: ~40 ms in the queue). Each strip
// uploads only its rows to the texture. The DVR draws each finished field from the same texture into the
// hardware encoder's surface.
public class MainActivity extends Activity implements Runnable, GLSurfaceView.Renderer {
    private GLSurfaceView view;
    private TextView text;
    private Button openBtn, recBtn;
    private LinearLayout controls;
    private volatile boolean running;
    private volatile boolean overlay = true;
    private Thread thread;
    private final ExecutorService playbackExec = Executors.newSingleThreadExecutor();
    private final AtomicInteger generation = new AtomicInteger();
    private volatile Process playback;
    private File capture;
    private volatile int playbackPort;
    private volatile Socket activeSocket;
    private static final int OPEN_CAPTURE = 51;
    private static final long MAX_CAPTURE = 2L * 1024 * 1024 * 1024;

    // the picture, shared between the network thread and the renderer (lock: this)
    private int fw = 0, fh = 0;
    private ByteBuffer px;              // fw*fh*4, direct
    private int dirty0 = Integer.MAX_VALUE, dirty1 = 0;
    private boolean sizeChanged = false, noSignal = true;
    private long fieldsDone = 0, fieldNs = 0;  // fields completed (a strip reached the bottom row)

    // renderer state (GL thread only)
    private int tex = 0, prog = 0, texW = 0, texH = 0, vw = 1, vh = 1;
    private FloatBuffer quad;
    private EGLSurface encSurface = EGL14.EGL_NO_SURFACE;
    private Recorder encFor = null;
    private long encodedField = -1;

    // DVR (UI thread starts/stops; GL thread draws)
    private volatile Recorder rec;
    private volatile Recorder recStopping;

    private volatile String status = "";
    private volatile String fps = "";
    private volatile String startMsg = "";

    // ------------------------------------------------------------------ UI
    private static GradientDrawable bg(int color) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(18);
        return d;
    }
    private Button button(String label, int color, float size) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextColor(Color.WHITE);
        b.setTextSize(size);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setBackground(bg(color));
        b.setPadding(8, 4, 8, 4);
        b.setMinWidth(0);
        b.setMinHeight(0);
        b.setMinimumWidth(0);
        b.setMinimumHeight(0);
        return b;
    }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON | WindowManager.LayoutParams.FLAG_FULLSCREEN);
        view = new GLSurfaceView(this);
        view.setEGLContextClientVersion(2);
        view.setEGLConfigChooser(this::chooseConfig);
        view.setRenderer(this);
        view.setRenderMode(GLSurfaceView.RENDERMODE_WHEN_DIRTY);
        text = new TextView(this);
        text.setTextColor(Color.YELLOW);
        text.setTextSize(13);
        text.setShadowLayer(3, 1, 1, Color.BLACK);
        text.setPadding(24, 12, 24, 12);

        // buttons on the right
        controls = new LinearLayout(this);
        controls.setOrientation(LinearLayout.VERTICAL);
        controls.setGravity(Gravity.CENTER);
        openBtn = button("OPEN", 0xcc303a46, 15);
        recBtn = button("REC", 0xcc303a46, 15);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(260, 150);
        lp.setMargins(0, 16, 0, 16);
        controls.addView(openBtn, lp);
        controls.addView(recBtn, new LinearLayout.LayoutParams(lp));
        Button stopBtn = button("STOP", 0xcc1f3b57, 15);
        controls.addView(stopBtn, new LinearLayout.LayoutParams(lp));
        openBtn.setOnClickListener(v -> chooseCapture());
        recBtn.setOnClickListener(v -> toggleRec());
        stopBtn.setOnClickListener(v -> stopPlayback());

        FrameLayout root = new FrameLayout(this);
        root.addView(view, new FrameLayout.LayoutParams(-1, -1));
        root.addView(text, new FrameLayout.LayoutParams(-1, -2, Gravity.TOP));
        FrameLayout.LayoutParams cp = new FrameLayout.LayoutParams(-2, -2, Gravity.END | Gravity.CENTER_VERTICAL);
        cp.setMargins(0, 0, 36, 0);
        root.addView(controls, cp);
        root.setOnTouchListener((v, e) -> {
            if (e.getAction() == MotionEvent.ACTION_DOWN) {
                overlay = !overlay;
                controls.setVisibility(overlay || rec != null ? View.VISIBLE : View.GONE);
                showText();
            }
            return true;
        });
        setContentView(root);
    }

    private void updateButtons() {
        runOnUiThread(() -> {
            Recorder r = rec;
            if (r != null) {
                long s = r.seconds();
                recBtn.setText(String.format("● %d:%02d\n%d MB", s / 60, s % 60, r.megabytes()));
                recBtn.setBackground(bg(0xddc62828));
            } else {
                recBtn.setText("REC");
                recBtn.setBackground(bg(0xcc303a46));
            }
        });
    }

    private void toggleRec() {
        if (rec != null) { stopRec(); return; }
        int w, h;
        synchronized (this) { w = fw; h = fh; }
        if (w == 0 || noSignal) { Toast.makeText(this, "no picture to record", Toast.LENGTH_SHORT).show(); return; }
        try {
            rec = new Recorder(this, w & ~15, h & ~15, 60);
            Toast.makeText(this, "recording to Movies/HotdogbFPV/" + rec.name, Toast.LENGTH_SHORT).show();
        } catch (Exception e) {
            rec = null;
            Toast.makeText(this, "DVR: " + e.getMessage(), Toast.LENGTH_LONG).show();
        }
        updateButtons();
    }

    private void stopRec() {
        final Recorder r = rec;
        if (r == null) return;
        rec = null;
        recStopping = r;
        view.requestRender();  // the GL thread lets go of the encoder surface, then finish() runs
        updateButtons();
    }

    private void chooseCapture() {
        stopPlayback();
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");
        startActivityForResult(intent, OPEN_CAPTURE);
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != OPEN_CAPTURE || resultCode != RESULT_OK || data == null || data.getData() == null) return;
        Uri uri = data.getData();
        int token = generation.incrementAndGet();
        startMsg = "Opening offline capture ...";
        showText();
        playbackExec.execute(() -> importAndPlay(uri, token));
    }

    // User-selected documents only. The native decoder is shipped in this APK and runs without root.
    private void importAndPlay(Uri uri, int token) {
        File tmp = null;
        Process child = null;
        try {
            String display = null;
            try (Cursor cursor = getContentResolver().query(uri, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
                if (cursor != null && cursor.moveToFirst()) display = cursor.getString(0);
            }
            String name = display == null ? "" : display.toLowerCase(Locale.ROOT);
            String suffix = name.endsWith(".cs16") ? ".cs16" : name.endsWith(".beats") ? ".beats" : "";
            if (suffix.isEmpty()) throw new Exception("choose a .beats or .cs16 capture");
            tmp = File.createTempFile("capture-", suffix, getCacheDir());
            long total = 0;
            try (InputStream input = getContentResolver().openInputStream(uri); FileOutputStream output = new FileOutputStream(tmp)) {
                if (input == null) throw new Exception("cannot read capture");
                byte[] block = new byte[1024 * 1024];
                int n;
                while ((n = input.read(block)) != -1) {
                    if (generation.get() != token) return;
                    total += n;
                    if (total > MAX_CAPTURE) throw new Exception("capture exceeds 2 GiB offline limit");
                    output.write(block, 0, n);
                }
            }
            if (total == 0 || total % (suffix.equals(".beats") ? 16 : 4) != 0) throw new Exception("invalid capture length");
            if (generation.get() != token) return;
            int port;
            try (ServerSocket socket = new ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"))) { port = socket.getLocalPort(); }
            File decoder = new File(getApplicationInfo().nativeLibraryDir, "libfpvrx_exec.so");
            if (!decoder.canExecute()) throw new Exception("bundled offline decoder unavailable for this Android ABI");
            child = new ProcessBuilder(decoder.getAbsolutePath(), "--file", tmp.getAbsolutePath(), "--loop", "--quiet", "--serve", Integer.toString(port))
                    .redirectErrorStream(true).start();
            synchronized (this) {
                if (generation.get() != token) return;
                capture = tmp; playback = child; playbackPort = port;
                tmp = null; child = null;
            }
            startMsg = "Decoding capture locally ...";
            showText();
            Process own = playback;
            if (own != null) {
                try (InputStream log = own.getInputStream()) { byte[] buffer = new byte[4096]; while (log.read(buffer) != -1) { } }
                int exit = own.waitFor();
                synchronized (this) {
                    if (generation.get() == token && playback == own) {
                        playback = null; playbackPort = 0;
                        if (capture != null) capture.delete(); capture = null;
                        startMsg = "Offline decoder stopped (" + exit + ")";
                        showText();
                    }
                }
            }
        } catch (Exception e) {
            if (generation.get() == token) { startMsg = "Offline playback: " + e.getMessage(); showText(); }
        } finally {
            if (child != null) child.destroyForcibly();
            if (tmp != null) tmp.delete();
        }
    }

    private void stopPlayback() {
        generation.incrementAndGet();
        Process process;
        File old;
        synchronized (this) { process = playback; playback = null; playbackPort = 0; old = capture; capture = null; noSignal = true; }
        Socket socket = activeSocket;
        if (socket != null) try { socket.close(); } catch (Exception ignored) { }
        if (process != null) process.destroyForcibly();
        if (old != null) old.delete();
        if (rec != null) stopRec();
        startMsg = "OFFLINE ONLY — choose a .beats or .cs16 capture; live RF is unavailable.";
        if (view != null) view.requestRender();
        if (text != null) showText();
    }

    @Override
    protected void onResume() {
        super.onResume();
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN);
        view.onResume();
        running = true;
        if (playback == null && startMsg.isEmpty()) startMsg = "OFFLINE ONLY — open an I/Q capture. Live RF unavailable.";
        thread = new Thread(this, "fpv");
        thread.setPriority(Thread.MAX_PRIORITY);
        thread.start();
    }

    @Override
    protected void onPause() {
        if (rec != null) stopRec();
        running = false;
        stopPlayback();
        try { if (thread != null) thread.join(1500); } catch (InterruptedException ignored) { }
        view.queueEvent(this::releaseEncoderSurface);
        view.onPause();
        super.onPause();
    }

    @Override protected void onDestroy() {
        stopPlayback();
        playbackExec.shutdownNow();
        super.onDestroy();
    }

    private long lastText = 0;
    private void showText() {
        final String s;
        if (noSignal) s = startMsg.isEmpty() ? (status.isEmpty() ? "waiting for the bundled offline decoder ..." : "NO SIGNAL  |  " + status) : startMsg;
        else s = overlay ? fps + "  |  " + status : "";
        runOnUiThread(() -> text.setText(s));
    }
    private void maybeText() {
        long t = System.nanoTime();
        if (t - lastText > 250_000_000L) {
            lastText = t;
            showText();
            updateButtons();
        }
    }

    private static int le(byte[] b, int o) {
        return (b[o] & 0xff) | (b[o + 1] & 0xff) << 8 | (b[o + 2] & 0xff) << 16 | (b[o + 3] & 0xff) << 24;
    }

    // ------------------------------------------------------------------ network thread
    @Override public void run() {
        byte[] hd = new byte[16], ext = new byte[8], row = null;
        while (running) {
            int port = playbackPort;
            if (port == 0) { showText(); try { Thread.sleep(200); } catch (InterruptedException ignored) { } continue; }
            try (Socket s = new Socket()) {
                activeSocket = s;
                s.connect(new InetSocketAddress("127.0.0.1", port), 1000);
                s.setSoTimeout(2000);
                startMsg = "";
                s.setTcpNoDelay(true);
                s.setReceiveBufferSize(4 << 20);
                DataInputStream in = new DataInputStream(new BufferedInputStream(s.getInputStream(), 1 << 20));
                long t0 = System.nanoTime();
                int nf = 0, lastSeq = -1;
                while (running) {
                    in.readFully(hd);
                    int magic = le(hd, 0);
                    if (magic == 0x53565046) {  // FPVS
                        int n = le(hd, 4);
                        if (n < 0 || n > 4096) throw new Exception("bad status");
                        byte[] t = new byte[n];
                        in.readFully(t);
                        status = new String(t, "UTF-8");
                        maybeText();
                        continue;
                    }
                    if (magic != 0x31565046 && magic != 0x32565046) throw new Exception("bad stream");
                    int w = le(hd, 4), h = le(hd, 8), seq = le(hd, 12);
                    if (w <= 0 || h <= 0) {
                        synchronized (this) { noSignal = true; }
                        view.requestRender();
                        maybeText();
                        continue;
                    }
                    if (w > 1920 || h > 1080) throw new Exception("invalid frame dimensions");
                    int y0 = 0, y1 = h;
                    if (magic == 0x32565046) {
                        in.readFully(ext);
                        y0 = le(ext, 0);
                        y1 = le(ext, 4);
                        if (y0 < 0 || y1 > h || y0 >= y1) throw new Exception("bad strip");
                    }
                    int n = (y1 - y0) * w * 4;
                    if (row == null || row.length < n) row = new byte[Math.max(n, w * h * 4)];
                    in.readFully(row, 0, n);
                    synchronized (this) {
                        if (px == null || fw != w || fh != h) {
                            px = ByteBuffer.allocateDirect(w * h * 4).order(ByteOrder.nativeOrder());
                            fw = w; fh = h; sizeChanged = true;
                            dirty0 = 0; dirty1 = h;
                        }
                        px.position(y0 * w * 4);
                        px.put(row, 0, n);
                        px.position(0);
                        dirty0 = Math.min(dirty0, y0);
                        dirty1 = Math.max(dirty1, y1);
                        noSignal = false;
                        if (y1 == h) { fieldsDone++; fieldNs = System.nanoTime(); }
                    }
                    view.requestRender();
                    if (lastSeq != -1 && seq - lastSeq > 0 && seq - lastSeq < 10) nf += seq - lastSeq;
                    lastSeq = seq;
                    long t = System.nanoTime();
                    if (t - t0 > 1000000000L) {
                        fps = String.format("%d x %d  %.1f fields/s", w, h, nf * 1e9 / (t - t0));
                        t0 = t;
                        nf = 0;
                    }
                    maybeText();
                }
            } catch (Exception e) {
                synchronized (this) { noSignal = true; }
                view.requestRender();
                showText();
                try { Thread.sleep(500); } catch (InterruptedException ignored) { }
            }
        }
    }

    // ------------------------------------------------------------------ renderer (GL thread)
    // An RGB888 config usable both for the screen and for the encoder's surface (EGL_RECORDABLE_ANDROID).
    private javax.microedition.khronos.egl.EGLConfig chooseConfig(EGL10 egl, javax.microedition.khronos.egl.EGLDisplay d) {
        int[] attr = {EGL10.EGL_RED_SIZE, 8, EGL10.EGL_GREEN_SIZE, 8, EGL10.EGL_BLUE_SIZE, 8,
                EGL10.EGL_RENDERABLE_TYPE, 4 /* EGL_OPENGL_ES2_BIT */, 0x3142 /* EGL_RECORDABLE_ANDROID */, 1, EGL10.EGL_NONE};
        javax.microedition.khronos.egl.EGLConfig[] c = new javax.microedition.khronos.egl.EGLConfig[1];
        int[] n = new int[1];
        if (egl.eglChooseConfig(d, attr, c, 1, n) && n[0] > 0) return c[0];
        int[] plain = {EGL10.EGL_RED_SIZE, 8, EGL10.EGL_GREEN_SIZE, 8, EGL10.EGL_BLUE_SIZE, 8,
                EGL10.EGL_RENDERABLE_TYPE, 4, EGL10.EGL_NONE};
        egl.eglChooseConfig(d, plain, c, 1, n);
        return c[0];
    }

    private static int shader(int type, String src) {
        int s = GLES20.glCreateShader(type);
        GLES20.glShaderSource(s, src);
        GLES20.glCompileShader(s);
        return s;
    }

    @Override public void onSurfaceCreated(GL10 gl, javax.microedition.khronos.egl.EGLConfig config) {
        // swap interval 0: eglSwapBuffers does not wait, the queue keeps only the newest picture
        EGL14.eglSwapInterval(EGL14.eglGetCurrentDisplay(), 0);
        prog = GLES20.glCreateProgram();
        GLES20.glAttachShader(prog, shader(GLES20.GL_VERTEX_SHADER,
                "attribute vec2 p; attribute vec2 t; varying vec2 v; void main(){ gl_Position = vec4(p, 0.0, 1.0); v = t; }"));
        GLES20.glAttachShader(prog, shader(GLES20.GL_FRAGMENT_SHADER,
                "precision mediump float; varying vec2 v; uniform sampler2D s; void main(){ gl_FragColor = texture2D(s, v); }"));
        GLES20.glLinkProgram(prog);
        float[] q = {-1, -1, 0, 1, 1, -1, 1, 1, -1, 1, 0, 0, 1, 1, 1, 0};  // x y u v (v flipped: row 0 at the top)
        quad = ByteBuffer.allocateDirect(q.length * 4).order(ByteOrder.nativeOrder()).asFloatBuffer();
        quad.put(q).position(0);
        int[] t = new int[1];
        GLES20.glGenTextures(1, t, 0);
        tex = t[0];
        GLES20.glBindTexture(GLES20.GL_TEXTURE_2D, tex);
        GLES20.glTexParameteri(GLES20.GL_TEXTURE_2D, GLES20.GL_TEXTURE_MIN_FILTER, GLES20.GL_LINEAR);
        GLES20.glTexParameteri(GLES20.GL_TEXTURE_2D, GLES20.GL_TEXTURE_MAG_FILTER, GLES20.GL_LINEAR);
        GLES20.glTexParameteri(GLES20.GL_TEXTURE_2D, GLES20.GL_TEXTURE_WRAP_S, GLES20.GL_CLAMP_TO_EDGE);
        GLES20.glTexParameteri(GLES20.GL_TEXTURE_2D, GLES20.GL_TEXTURE_WRAP_T, GLES20.GL_CLAMP_TO_EDGE);
        GLES20.glPixelStorei(GLES20.GL_UNPACK_ALIGNMENT, 4);
        texW = texH = 0;
        encSurface = EGL14.EGL_NO_SURFACE;  // a new context: any old encoder surface went with the old one
        encFor = null;
        synchronized (this) { sizeChanged = true; dirty0 = 0; dirty1 = fh; }
    }

    @Override public void onSurfaceChanged(GL10 gl, int w, int h) { vw = w; vh = h; }

    private void drawQuad() {
        GLES20.glUseProgram(prog);
        int pa = GLES20.glGetAttribLocation(prog, "p"), ta = GLES20.glGetAttribLocation(prog, "t");
        quad.position(0);
        GLES20.glVertexAttribPointer(pa, 2, GLES20.GL_FLOAT, false, 16, quad);
        GLES20.glEnableVertexAttribArray(pa);
        quad.position(2);
        GLES20.glVertexAttribPointer(ta, 2, GLES20.GL_FLOAT, false, 16, quad);
        GLES20.glEnableVertexAttribArray(ta);
        GLES20.glActiveTexture(GLES20.GL_TEXTURE0);
        GLES20.glBindTexture(GLES20.GL_TEXTURE_2D, tex);
        GLES20.glUniform1i(GLES20.glGetUniformLocation(prog, "s"), 0);
        GLES20.glDrawArrays(GLES20.GL_TRIANGLE_STRIP, 0, 4);
    }

    private void releaseEncoderSurface() {
        if (encSurface != EGL14.EGL_NO_SURFACE) {
            EGL14.eglDestroySurface(EGL14.eglGetCurrentDisplay(), encSurface);
            encSurface = EGL14.EGL_NO_SURFACE;
        }
        encFor = null;
        Recorder r = recStopping;
        if (r != null) {
            recStopping = null;
            new Thread(() -> {
                r.finish();
                runOnUiThread(() -> Toast.makeText(this, "saved Movies/HotdogbFPV/" + r.name, Toast.LENGTH_SHORT).show());
            }, "dvr-finish").start();
        }
    }

    // draw the current picture into the encoder's surface (GL thread)
    private void encodeField(Recorder r, long ptsNs) {
        EGLDisplay dpy = EGL14.eglGetCurrentDisplay();
        EGLContext ctx = EGL14.eglGetCurrentContext();
        EGLSurface draw = EGL14.eglGetCurrentSurface(EGL14.EGL_DRAW), read = EGL14.eglGetCurrentSurface(EGL14.EGL_READ);
        if (encFor != r) {
            if (encSurface != EGL14.EGL_NO_SURFACE) EGL14.eglDestroySurface(dpy, encSurface);
            int[] id = new int[1];
            EGL14.eglQueryContext(dpy, ctx, EGL14.EGL_CONFIG_ID, id, 0);
            EGLConfig[] cfg = new EGLConfig[1];
            int[] n = new int[1];
            EGL14.eglChooseConfig(dpy, new int[]{EGL14.EGL_CONFIG_ID, id[0], EGL14.EGL_NONE}, 0, cfg, 0, 1, n, 0);
            encSurface = EGL14.eglCreateWindowSurface(dpy, cfg[0], r.input, new int[]{EGL14.EGL_NONE}, 0);
            encFor = r;
            if (encSurface == EGL14.EGL_NO_SURFACE) return;
        }
        if (encSurface == EGL14.EGL_NO_SURFACE) return;
        if (!EGL14.eglMakeCurrent(dpy, encSurface, encSurface, ctx)) return;
        GLES20.glViewport(0, 0, r.width, r.height);
        drawQuad();
        EGLExt.eglPresentationTimeANDROID(dpy, encSurface, ptsNs);
        EGL14.eglSwapBuffers(dpy, encSurface);
        EGL14.eglMakeCurrent(dpy, draw, read, ctx);
    }

    @Override public void onDrawFrame(GL10 gl) {
        boolean show;
        long fields, fNs;
        synchronized (this) {
            show = !noSignal && px != null;
            fields = fieldsDone;
            fNs = fieldNs;
            if (px != null) {
                if (sizeChanged || texW != fw || texH != fh) {
                    GLES20.glBindTexture(GLES20.GL_TEXTURE_2D, tex);
                    px.position(0);
                    GLES20.glTexImage2D(GLES20.GL_TEXTURE_2D, 0, GLES20.GL_RGBA, fw, fh, 0, GLES20.GL_RGBA, GLES20.GL_UNSIGNED_BYTE, px);
                    texW = fw; texH = fh; sizeChanged = false;
                } else if (dirty1 > dirty0) {
                    GLES20.glBindTexture(GLES20.GL_TEXTURE_2D, tex);
                    px.position(dirty0 * fw * 4);
                    GLES20.glTexSubImage2D(GLES20.GL_TEXTURE_2D, 0, 0, dirty0, fw, dirty1 - dirty0, GLES20.GL_RGBA, GLES20.GL_UNSIGNED_BYTE, px);
                }
                px.position(0);
                dirty0 = Integer.MAX_VALUE;
                dirty1 = 0;
            }
        }
        GLES20.glViewport(0, 0, vw, vh);
        GLES20.glClearColor(0, 0, 0, 1);
        GLES20.glClear(GLES20.GL_COLOR_BUFFER_BIT);
        if (show && texW != 0) {
            // 4:3, as large as fits
            int w = vw, h = vw * 3 / 4;
            if (h > vh) { h = vh; w = vh * 4 / 3; }
            GLES20.glViewport((vw - w) / 2, (vh - h) / 2, w, h);
            drawQuad();
        }
        // DVR: once per finished field, after the screen's draw (the screen comes first)
        if (recStopping != null) releaseEncoderSurface();
        Recorder r = rec;
        if (r != null && show && texW != 0 && fields != encodedField) {
            encodedField = fields;
            encodeField(r, fNs);
        }
    }
}
