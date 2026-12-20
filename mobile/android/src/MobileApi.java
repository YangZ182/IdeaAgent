package com.zheyang.ideaagent.android;

import android.content.Context;
import android.content.SharedPreferences;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import org.json.JSONException;
import org.json.JSONObject;

final class MobileApi {
    private static final String PREFIX = "/api/idea-agent/mobile";
    private final String server;
    private final String token;

    static SharedPreferences settings(Context context) {
        return context.getSharedPreferences("monitor", Context.MODE_PRIVATE);
    }

    MobileApi(SharedPreferences settings) {
        server = settings.getString("server", "");
        token = settings.getString("token", "");
    }

    static String sessionPath(String id, String action) {
        return "/session/" + id + "/" + action;
    }

    JSONObject request(String path, JSONObject body) throws IOException, JSONException {
        HttpURLConnection connection = (HttpURLConnection) new URL(server + PREFIX + path).openConnection();
        try {
            connection.setConnectTimeout(2500);
            connection.setReadTimeout(2500);
            connection.setInstanceFollowRedirects(false);
            connection.setRequestProperty("x-physio-token", token);
            if (body != null) {
                connection.setRequestMethod("POST");
                connection.setDoOutput(true);
                connection.setRequestProperty("Content-Type", "application/json");
                try (OutputStream output = connection.getOutputStream()) {
                    output.write(body.toString().getBytes(StandardCharsets.UTF_8));
                }
            }
            int code = connection.getResponseCode();
            if (code < 200 || code >= 300) {
                throw new HttpError(code);
            }
            try (InputStream input = connection.getInputStream(); ByteArrayOutputStream data = new ByteArrayOutputStream()) {
                byte[] buffer = new byte[4096];
                int count;
                while ((count = input.read(buffer)) != -1) {
                    data.write(buffer, 0, count);
                }
                return new JSONObject(data.toString("UTF-8"));
            }
        } finally {
            connection.disconnect();
        }
    }

    static final class HttpError extends IOException {
        final int code;

        HttpError(int code) {
            super("HTTP " + code);
            this.code = code;
        }
    }
}
