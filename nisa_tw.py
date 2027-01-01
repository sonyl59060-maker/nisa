import sys, base64, pathlib
JAVA = r'''package io.github.ybshayu.ns.binder;

import android.os.Handler;
import android.os.Looper;
import android.os.Message;

import java.lang.reflect.Method;

/** TopWay (com.tw.*) Bluetooth module, reached through android.tw.john.TWUtil channel 8. */
public final class TwBtClient {

    public interface Listener {
        void onSong(String title, String artist, String album);
        void onPlaying(boolean playing);
        void onProgress(long posMs, long lenMs);
        void onLog(String line);
    }

    private static final String CLS = "android.tw.john.TWUtil";
    private static final short[] IDS = {262, 267, 274, 513, 515, 769, 1296, (short) 40456, (short) 40477};

    private final Listener listener;
    private Object tw;
    private Method write1, write3, write2;
    private boolean connected, playing;
    private int msCount, asked;

    private final Handler handler = new Handler(Looper.getMainLooper()) {
        @Override
        public void handleMessage(Message m) {
            try {
                receive(m);
            } catch (Throwable t) {
                listener.onLog("消息处理异常 " + t);
            }
        }
    };

    private final Runnable query = new Runnable() {
        @Override
        public void run() {
            try {
                write1.invoke(tw, 8);   // phone link state
                write1.invoke(tw, 16);  // music state
            } catch (Throwable t) {
                listener.onLog("查询失败 " + t);
            }
            if (!connected && ++asked < 3) handler.postDelayed(this, 5000);
        }
    };

    public TwBtClient(Listener listener) {
        this.listener = listener;
    }

    public static boolean supported() {
        try {
            Class.forName(CLS);
        } catch (Throwable t) {
            return false;
        }
        try {
            Class<?> sp = Class.forName("android.os.SystemProperties");
            Object v = sp.getMethod("getInt", String.class, int.class)
                    .invoke(null, "persist.tw.bt.module", 2);
            return ((Integer) v).intValue() != 0;
        } catch (Throwable t) {
            return true;
        }
    }

    public boolean open() {
        try {
            Class<?> k = Class.forName(CLS);
            Object o = k.getConstructor(int.class).newInstance(8);
            Object result;
            try {
                result = k.getMethod("open", short[].class, int.class).invoke(o, IDS, 115200);
            } catch (NoSuchMethodException e) {
                result = k.getMethod("open", short[].class).invoke(o, (Object) IDS);
            }
            write1 = k.getMethod("write", int.class);
            write2 = k.getMethod("write", int.class, int.class);
            write3 = k.getMethod("write", int.class, int.class, int.class);
            k.getMethod("start").invoke(o);
            k.getMethod("addHandler", String.class, Handler.class).invoke(o, "NisaBt", handler);
            tw = o;
            listener.onLog("TWUtil(8) 已打开, open=" + result);
            handler.post(query);
            return true;
        } catch (Throwable t) {
            listener.onLog("TWUtil(8) 打开失败 " + t + " / " + t.getCause());
            return false;
        }
    }

    public void close() {
        handler.removeCallbacks(query);
        if (tw == null) return;
        try {
            Class<?> k = tw.getClass();
            k.getMethod("removeHandler", String.class).invoke(tw, "NisaBt");
            k.getMethod("stop").invoke(tw);
            k.getMethod("close").invoke(tw);
        } catch (Throwable t) {
            listener.onLog("关闭异常 " + t);
        }
        tw = null;
    }

    public boolean isConnected() {
        return connected;
    }

    public void play() {
        if (!playing) control(0);
    }

    public void pause() {
        if (playing) control(0);
    }

    public void next() {
        control(2);
    }

    public void prev() {
        control(3);
    }

    private void control(int key) {
        if (tw == null) return;
        try {
            write3.invoke(tw, 40465, 192, 8); // make Bluetooth the audio source
            write2.invoke(tw, 20, key);
        } catch (Throwable t) {
            listener.onLog("按键发送失败 " + t);
        }
    }

    private static String text(Object obj, String field) {
        if (obj == null) return null;
        Object v = null;
        if (obj instanceof String || obj instanceof byte[]) {
            if ("obj3".equals(field)) v = obj;
        } else {
            try {
                v = obj.getClass().getField(field).get(obj);
            } catch (Throwable ignored) {
            }
        }
        if (v instanceof byte[]) v = new String((byte[]) v);
        if (!(v instanceof String)) return null;
        String s = ((String) v).trim();
        return s.length() == 0 ? null : s;
    }

    private void setConnected(boolean on) {
        if (connected == on) return;
        connected = on;
        listener.onLog(on ? "手机已连接" : "手机已断开");
        if (!on) {
            playing = false;
            listener.onPlaying(false);
        }
    }

    private static boolean readable(String s) {
        if (s == null) return false;
        for (char c : s.toCharArray()) {
            boolean ok = (c >= 0x20 && c < 0x250)          // Latin
                    || (c >= 0x2010 && c < 0x2070)         // punctuation
                    || (c >= 0x3000 && c < 0x3100)         // CJK punctuation, kana
                    || (c >= 0x4e00 && c < 0xa000)         // Chinese
                    || (c >= 0xac00 && c < 0xd7b0)         // Korean
                    || (c >= 0xff00 && c < 0xfff0);        // full width
            if (!ok) return false;
        }
        return true;
    }

    /** Raw form of a song message, to work out the text encoding. */
    private void dump(Object obj) {
        if (obj == null) return;
        StringBuilder b = new StringBuilder("原始 ").append(obj.getClass().getName());
        try {
            if (obj instanceof String || obj instanceof byte[]) {
                b.append(' ').append(hex(obj));
            } else {
                for (java.lang.reflect.Field f : obj.getClass().getFields()) {
                    b.append(' ').append(f.getName()).append('=').append(hex(f.get(obj)));
                }
            }
        } catch (Throwable t) {
            b.append(' ').append(t);
        }
        listener.onLog(b.toString());
    }

    private static String hex(Object v) {
        if (v == null) return "null";
        StringBuilder b = new StringBuilder();
        if (v instanceof byte[]) {
            for (byte x : (byte[]) v) b.append(String.format("%02x ", x & 255));
        } else if (v instanceof String) {
            for (char c : ((String) v).toCharArray()) b.append(String.format("%04x ", (int) c));
        } else {
            b.append(v);
        }
        return b.toString();
    }

    private void receive(Message m) {
        // Message 4 carries the phone's name and address: never logged.
        // 71 is progress, once a second: only the first few are logged.
        // 33 and 54 carry device addresses: only the message number is logged.
        if (m.what == 33 || m.what == 54) {
            listener.onLog("收到 " + m.what + "（内容略）");
        } else if (m.what != 4 && (m.what != 71 || msCount++ < 3)) {
            listener.onLog("收到 " + m.what + " " + m.arg1 + "," + m.arg2
                    + " [" + text(m.obj, "obj3") + "] [" + text(m.obj, "obj4") + "]");
        }
        if (m.what == 55) dump(m.obj);
        switch (m.what) {
            case 7:
                setConnected(m.arg1 == 2);
                break;
            case 9:
                setConnected(m.arg1 >= 3 && m.arg1 <= 6);
                break;
            case 21:
                playing = m.arg1 != 0;
                listener.onPlaying(playing);
                break;
            case 55: {
                String title = text(m.obj, "obj3");
                String artist = text(m.obj, "obj4");
                String album = null;
                int cut = artist == null ? -1 : artist.lastIndexOf("-#");
                if (cut >= 0) {
                    album = artist.substring(cut + 2);
                    artist = artist.substring(0, cut);
                }
                // This firmware can put stray memory in the second field: drop it.
                if (!readable(artist)) artist = null;
                if (!readable(album)) album = null;
                setConnected(true);
                listener.onSong(title, artist, album);
                break;
            }
            case 71:
                listener.onProgress(m.arg1 & Integer.MAX_VALUE, Math.max(0, m.arg2));
                break;
            default:
                break;
        }
    }
}
'''
KEY = '/u3+7QAAAAIAAAABAAAAAQAPYW5kcm9pZGRlYnVna2V5AAABos8iVv0AAAT+MIIE+jAMBgorBgEEASoCEQEBBIIE6JZ3ldwZYdtfDe9LikePo+yGPjXDdO7wVrw7HB1hzYi4ml952tHGKwXpChWOFfc4KkvRcLBFDleLtLzdX8oOqiDZBS+vZCulrLf+IMGRZ27rP+GqrjBYO1rrN8AUYxxYYVMo/1UL9M7w7eI28VRwF0RFvJQ8n3iXVeRz3iecFefH1LZTjFP3HL2278xKBo0lARHmpgnvLd3XLmnq1DSioKt4wvXLvkqIe+JgnM5zj+grt3hlBYLDpYmyKP7K97S4GaL86RqGL1zr4l6Ef+PeP52VHW/fnhZpwMSecZvbZL3SPyMEgZa13HJMUuMCZI6qMARKcNmTLbbc7xxZG7hgN06wMyIWBj58jaDcJE6gd50ZmvirZLC9XJU8GdVfBpDsowFU4Ek3CSbjMLIkrAEzKbROOG1ZWpmS5aYBOeOQBx+qN8J0F8yEpvLQVIPTFk8pKh4gqpDtJWdJowsdjeqhfC2QgPWj4hQfFEI4fvsPnWcfvQL2DKcn7LKJ68j/s8Z6X+lO3gsQ1/b2LOk/oHG1RHlSN6K8zoa2gO4/KiUO/T7VBXoUFmsIGaj439aP4aL8gt3tas9xENynJKykQEGJCBMt/Jbs9QEPVAO++Xz3aPWzlDA1ftEjP4oxqWAUpKrQcR1GjGW+dQAQumdCb4o6KNn3u7+izp84mG7EsyN/G1ewhLVUN9BOW3CG9OVqd/NnG9MWAxdNMHc7ZjE0lRprwnUcbA3YimyE6KKAAjhb4TGujtgLQcRo4wH/Wm/M5IfPzfIaft8YZDD0sTxu1XM3Ny3zTA+1RMIpl1Cnu08Y2oZjQgg6qxuYKDCxJmpnf4BJy5p66OUtBMsLDY3VbBDvCQ7tgwVf0JbGmSkmcQ04WXhTqW9eZMEkwIHATOQjC0F3OZBCVBibFSF0QKfvgsMQoUzmpYrfsfrRYh0doDIaTV/QeZmEdx37Nm1fg+gwQZBaBxxFgdwMGX5y+ErDYF0iBOTw74X9NnZtWRcTbdWxEldpzpr9mSD5F+SdGselJfwJQke5Ro219im6FoMggCH3Ioj/zXgHj2NA1isCSOi3C44nRI+J1KGTmYuyX4SY/ZfnJhvhcr8EnkMf6a4Ks80lsBjjTWijC4wW/TmC2XD0mJxWxlHjwZ9s8pqstVkR7NYYehzf6Vdbf68j0Vye0jZ6ezp+DUTERPtzwTOWab1pYTzkG0ktrtQ+5ySOZJiqviWJp5DZnZ0fKuFdYY1cjKCY1nbCTrOAkd5e41xSQFnCcSG/OBcFK7JhWmFSzLYJjff7/Zk8ERgb7enxMhZW3xtkxxr7L6W8Z8ZG8LhR20pBd7+0KqDMiyoDgBuHxnFrH9kEypZYu0G6GZSM/cf8ZXaExqrH+C3uLs6fvO9uhYla9QXY090GrPgwK3e4JIIOLAj9eAx34ZaJqkTwZpfQ43rowvrkLJTgbWPDdDT0ys1C86n6+dTr7+PCQvZYQGdE+3E6K+qPj29Utb/DDfVSizez5THJzIFvbD2tLm/PnHxhAjpQW/RLJGKg+ZM4W/dOIs8V4AOCzGGBT2Ml2DMW2iP1VrCqFS1X/m37Q5NIQizHJYYTRlR4mesqJejwUCcvXvjf18/FIg++V5MwoPhveM7Rl16glBqv2k+nAD22ZkD7bLEVzy9xW2KDOBa2ziqZ/SuRjRl+PcLhfI1rAAAAAQAFWC41MDkAAAMYMIIDFDCCAfygAwIBAgIJAMpQfDnBPKjfMA0GCSqGSIb3DQEBDAUAMDcxCzAJBgNVBAYTAlVTMRAwDgYDVQQKEwdBbmRyb2lkMRYwFAYDVQQDEw1BbmRyb2lkIERlYnVnMCAXDTI3MDEwMTAyNDQyM1oYDzIwNTQwNTE5MDI0NDIzWjA3MQswCQYDVQQGEwJVUzEQMA4GA1UEChMHQW5kcm9pZDEWMBQGA1UEAxMNQW5kcm9pZCBEZWJ1ZzCCASIwDQYJKoZIhvcNAQEBBQADggEPADCCAQoCggEBAMGdBxLSqL0QND64bn1aPKpLmQQ05tCtMwIGqkSOP98BI4g9wrsFsmxB33j7UQjAqLwBRmpyIl6v2E4kek1JDF5nikTrDYjsyo/ktdbKS2pCKTOflbx21RYtIiEAVE9Y4tGqU9gqRTQoc9rEcoTfjoTekCUlgXvOIUQntFkahWM504dQtfsT4ZxLDGML+44/99vFDaZtp3QQt4gf2QYr1MmL6xuWbw9JgYR8mrF+rstz5Q6C5Vxaibph2DppaiqiRe8WhoFLB0+DI3xyyA8TW4wVy11iX248Qo7mzM/eVbNmnFa/41rivmZOF3LlHVy8StfKrVwPp+ce/1ypE2PRz/UCAwEAAaMhMB8wHQYDVR0OBBYEFLYjGYlH3M90SfSh55h1LXxondG0MA0GCSqGSIb3DQEBDAUAA4IBAQAH5ESq5odE0kKloYQZ9ykbttjAe18+jKaIkDhc8A0+eN4MO+F34on7SEsi9Vf2cUu9sWzyC5NLy9cGSfI+eYgZYlL6g9238aAIW9zvlvKm9E51hvXv8eoRI+H2bqwv9WoFliH7i1fMKmDH0lI0dfcBZ1OxkoPO3KNrmWNjv3LXSQqFI6TGMBF6A2tpJD7/TURq/DQuUHxX+icUlDCEMaFyqDHVCn+9xZTRTukzqXsEg3X9Kr9OfBsV+c1MenEsnr+fs9sm4fXBIfDuXitfJzn2bkVFOw5WKnAfH+1tuAFMkG6CwZoesfK/FjIJ30cd9ayHsPm+aWVXiQveQNra6VVPgSm4LK6gTUq3hc6skH598bGe4y8='
LYRIC = r'''package io.github.ybshayu.ns.binder;

import android.app.Activity;
import android.graphics.Color;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Full screen view of the lyric lines the phone sends one at a time over Bluetooth. */
public final class BtLyricScreen {

    private static final String[] lines = new String[4];   // last one is current
    private static String song = "";
    private static long lastLineAt;

    private static final Handler handler = new Handler(Looper.getMainLooper());
    private static Runnable ticker;

    private BtLyricScreen() {
    }

    public static void push(String songName, String line) {
        if (songName != null && !songName.equals(song)) {
            song = songName;
            for (int i = 0; i < lines.length; i++) lines[i] = null;
        }
        lastLineAt = System.currentTimeMillis();
        if (line == null || line.equals(lines[lines.length - 1])) return;
        System.arraycopy(lines, 1, lines, 0, lines.length - 1);
        lines[lines.length - 1] = line;
    }

    /** A message without the lyric format: the phone is not sending lyrics now. */
    public static void stop() {
        lastLineAt = 0;
    }

    public static void attach(final Activity activity) {
        final ViewGroup root = (ViewGroup) activity.findViewById(android.R.id.content);
        if (root == null || root.findViewWithTag("btLyricButton") != null) return;

        final LinearLayout screen = new LinearLayout(activity);
        screen.setOrientation(LinearLayout.VERTICAL);
        screen.setGravity(Gravity.CENTER);
        screen.setBackgroundColor(Color.BLACK);
        screen.setPadding(30, 20, 30, 20);
        screen.setVisibility(View.GONE);

        final TextView header = text(activity, 20, 0xFF8899AA);
        screen.addView(header);
        final TextView[] rows = new TextView[lines.length];
        for (int i = 0; i < rows.length; i++) {
            boolean current = i == rows.length - 1;
            rows[i] = text(activity, current ? 46 : 28, current ? Color.WHITE : 0xFF666E7A);
            rows[i].setPadding(0, 14, 0, 0);
            screen.addView(rows[i]);
        }

        final TextView button = text(activity, 20, Color.WHITE);
        button.setTag("btLyricButton");
        button.setText("全屏歌词");
        button.setBackgroundColor(0xAA000000);
        button.setPadding(20, 16, 20, 16);
        button.setVisibility(View.GONE);

        button.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                screen.setVisibility(View.VISIBLE);
            }
        });
        screen.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                screen.setVisibility(View.GONE);
            }
        });

        root.addView(button, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.RIGHT | Gravity.CENTER_VERTICAL));
        root.addView(screen, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        if (ticker != null) handler.removeCallbacks(ticker);
        ticker = new Runnable() {
            public void run() {
                boolean fresh = System.currentTimeMillis() - lastLineAt < 120000;
                button.setVisibility(fresh ? View.VISIBLE : View.GONE);
                header.setText(song);
                for (int i = 0; i < rows.length; i++) {
                    rows[i].setText(lines[i] == null ? "" : lines[i]);
                }
                handler.postDelayed(this, 300);
            }
        };
        handler.post(ticker);
    }

    private static TextView text(Activity a, int sizeSp, int color) {
        TextView t = new TextView(a);
        t.setTextSize(sizeSp);
        t.setTextColor(color);
        t.setGravity(Gravity.CENTER);
        return t;
    }
}
'''
root = pathlib.Path(sys.argv[1])
base = root / 'launcher/app/src/main/java/io/github/ybshayu/ns'
hub = base / 'data/DataHub.java'
s = hub.read_text(encoding='utf-8')

def sub(old, new, count=1):
    global s
    n = s.count(old)
    assert n == count, (old, n)
    s = s.replace(old, new)

sub('import io.github.ybshayu.ns.binder.BtMusicClient;\n',
    'import io.github.ybshayu.ns.binder.BtMusicClient;\nimport io.github.ybshayu.ns.binder.TwBtClient;\n')
sub('    private BtMusicClient btMusic;\n', '''    private BtMusicClient btMusic;
    private TwBtClient twBt;

    /** 只在 NiSA 显示在前台时读蓝牙模块，减少对原车蓝牙应用的干扰。 */
    public void btForeground(boolean front) {
        if (!TwBtClient.supported()) return;
        if (front) {
            connectTwBt();
        } else if (twBt != null) {
            twBt.close();
            twBt = null;
        }
    }

    private void connectTwBt() {
        if (twBt != null) return;
        TwBtClient c = new TwBtClient(new TwBtClient.Listener() {
            public void onSong(String title, String artist, String album) {
                // 手机开了"车载歌词"时：歌名栏是歌词，歌手栏是"歌名 - 歌手"
                if (artist != null && artist.contains(" - ")) {
                    int cut = artist.indexOf(" - ");
                    updateTrack(artist.substring(0, cut), artist.substring(cut + 3), album, 0);
                    if (title != null) updateLyricLine(title);
                    io.github.ybshayu.ns.binder.BtLyricScreen.push(artist, title);
                } else {
                    io.github.ybshayu.ns.binder.BtLyricScreen.stop();
                    updateTrack(title, artist, album, 0);
                }
            }
            public void onPlaying(boolean playing) { updatePlayStatus(playing); }
            public void onProgress(long pos, long len) { updateProgress(pos, len); }
            public void onLog(String line) { fl().log("TWBT", line); }
        });
        if (c.open()) twBt = c;
    }

''')
sub('        if (btMusic != null) return;   // 已连上（重试任务的保护）\n',
    '''        if (TwBtClient.supported()) {
            connectTwBt();
            return;
        }
        if (btMusic != null) return;   // 已连上（重试任务的保护）
''')
sub('    public boolean isBtMusicConnected() {\n',
    '    public boolean isBtMusicConnected() {\n        if (twBt != null) return twBt.isConnected();\n')
for name in ['Play', 'Pause']:
    sub('    public void music%s() {\n' % name,
        '    public void music%s() {\n        if (twBt != null) { twBt.%s(); return; }\n' % (name, name.lower()))
for tag, m in [('prev', 'prev'), ('next', 'next')]:
    old = '        fl().log("BTM", "指令 %s, binder=" + (btMusic != null ? "已连接" : "未连接"));\n' % tag
    sub(old, '        if (twBt != null) { twBt.%s(); return; }\n' % m + old)
sub('            return btMusic != null;\n        }\n        return false;',
    '            return btMusic != null || twBt != null;\n        }\n        return false;')
sub('it.up = HsaeService.isAlive(it.service);',
    'it.up = HsaeService.isAlive(it.service)\n                    || (twBt != null && HsaeService.BT_MUSIC_MANAGER.equals(it.service));')
sub('        main.removeCallbacks(keyTypeDump);\n        if (btMusic != null) {',
    '        main.removeCallbacks(keyTypeDump);\n        if (twBt != null) { twBt.close(); twBt = null; }\n        if (btMusic != null) {')
hub.write_text(s, encoding='utf-8')
flp = base / 'diag/FlightLog.java'
f = flp.read_text(encoding='utf-8')
assert f.count('private static File findUsbDir()') == 1
flp.write_text(f.replace('private static File findUsbDir()', 'public static File findUsbDir()'), encoding='utf-8')
(base / 'binder/TwBtClient.java').write_text(JAVA, encoding='utf-8')
key = root / 'launcher/keystore'
key.mkdir(exist_ok=True)
(key / 'debug.keystore').write_bytes(base64.b64decode(KEY))
act = base / 'HomeActivity.java'
a = act.read_text(encoding='utf-8')
for old, extra in [('        super.onResume();\n', '        hub.btForeground(true);\n        io.github.ybshayu.ns.binder.BtLyricScreen.attach(this);\n'),
                   ('        super.onPause();\n', '        hub.btForeground(false);\n')]:
    assert a.count(old) == 1, old
    a = a.replace(old, old + extra)
act.write_text(a, encoding='utf-8')
(base / 'binder/BtLyricScreen.java').write_text(LYRIC, encoding='utf-8')
print('patched')
