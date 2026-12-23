package app.curiosity.backup;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import androidx.activity.result.ActivityResult;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.ActivityCallback;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;

@CapacitorPlugin(name = "CuriosityBackup")
public final class CuriosityBackupPlugin extends Plugin {
    // Never put a reader's (potentially large) JSON into an Activity state Bundle.
    @Override
    protected Bundle saveInstanceState() { return null; }

    @PluginMethod
    public void save(PluginCall call) {
        String json = call.getString("json");
        if (json == null || json.isEmpty()) {
            call.reject("备份为空");
            return;
        }
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT)
            .addCategory(Intent.CATEGORY_OPENABLE)
            .setType("application/json")
            .putExtra(Intent.EXTRA_TITLE, "Curiosity-" + System.currentTimeMillis() / 1000 + ".json");
        try {
            startActivityForResult(call, intent, "onDocument");
        } catch (RuntimeException e) {
            call.reject("无法打开系统文件选择器");
        }
    }

    @ActivityCallback
    private void onDocument(PluginCall call, ActivityResult result) {
        if (call == null) return;
        if (result.getResultCode() != Activity.RESULT_OK) {
            call.resolve(new JSObject().put("saved", false));
            return;
        }
        Intent data = result.getData();
        Uri uri = data == null ? null : data.getData();
        String json = call.getString("json");
        if (uri == null || !"content".equals(uri.getScheme()) || json == null) {
            call.reject("无法打开文件，请重新选择保存位置");
            return;
        }
        bridge.execute(() -> {
            try (OutputStream out = getContext().getContentResolver().openOutputStream(uri, "wt")) {
                if (out == null) throw new IOException();
                out.write(json.getBytes(StandardCharsets.UTF_8));
            } catch (IOException | RuntimeException e) {
                call.reject("无法写入备份，请检查剩余空间或更换位置");
                return;
            }
            call.resolve(new JSObject().put("saved", true));
        });
    }
}
