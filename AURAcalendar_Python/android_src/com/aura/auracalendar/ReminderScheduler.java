package com.aura.auracalendar;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.provider.Settings;
import android.os.Build;

import org.json.JSONObject;
import java.util.Map;

/** Schedules durable Android alarms and keeps their payloads for reboot recovery. */
public final class ReminderScheduler {
    private static final String PREFS = "aura_calendar_alarms";
    private static final String PREFIX = "alarm.";
    private ReminderScheduler() {}

    private static int requestCode(String id) { return id.hashCode() & 0x7fffffff; }

    private static PendingIntent pending(Context context, String id, long at, String title, String body) {
        Intent intent = new Intent(context, ReminderReceiver.class);
        intent.setAction("com.aura.auracalendar.REMINDER." + id);
        intent.putExtra("alarm_id", id);
        intent.putExtra("title", title);
        intent.putExtra("body", body);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 23) flags |= PendingIntent.FLAG_IMMUTABLE;
        return PendingIntent.getBroadcast(context, requestCode(id), intent, flags);
    }

    public static void schedule(Context context, String id, long atMillis, String title, String body) {
        Context app = context.getApplicationContext();
        AlarmManager manager = (AlarmManager) app.getSystemService(Context.ALARM_SERVICE);
        PendingIntent operation = pending(app, id, atMillis, title, body);
        if (manager != null) {
            if (Build.VERSION.SDK_INT >= 23) {
                try {
                    if (Build.VERSION.SDK_INT < 31 || manager.canScheduleExactAlarms()) {
                        manager.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, atMillis, operation);
                    } else {
                        manager.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, atMillis, operation);
                    }
                } catch (SecurityException ex) {
                    manager.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, atMillis, operation);
                }
            } else {
                manager.setExact(AlarmManager.RTC_WAKEUP, atMillis, operation);
            }
        }
        try {
            JSONObject item = new JSONObject();
            item.put("at", atMillis); item.put("title", title); item.put("body", body);
            app.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(PREFIX + id, item.toString()).apply();
        } catch (Exception ignored) {}
    }

    public static void cancel(Context context, String id) {
        Context app = context.getApplicationContext();
        AlarmManager manager = (AlarmManager) app.getSystemService(Context.ALARM_SERVICE);
        if (manager != null) manager.cancel(pending(app, id, 0L, "", ""));
        app.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().remove(PREFIX + id).apply();
    }

    public static void requestExactAlarmPermission(Context context) {
        if (Build.VERSION.SDK_INT >= 31) {
            AlarmManager manager = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
            if (manager != null && !manager.canScheduleExactAlarms()) {
                Intent intent = new Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM,
                    Uri.parse("package:" + context.getPackageName()));
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                context.startActivity(intent);
            }
        }
    }

    public static boolean hasPending(Context context, String id) {
        return context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE).contains(PREFIX + id);
    }

    public static void clearAll(Context context) {
        Context app = context.getApplicationContext();
        SharedPreferences prefs = app.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        Map<String, ?> all = prefs.getAll();
        for (String key : all.keySet()) {
            if (key.startsWith(PREFIX)) cancel(app, key.substring(PREFIX.length()));
        }
    }

    static void restoreAfterBoot(Context context) {
        Context app = context.getApplicationContext();
        SharedPreferences prefs = app.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        Map<String, ?> all = prefs.getAll();
        for (Map.Entry<String, ?> entry : all.entrySet()) {
            if (!entry.getKey().startsWith(PREFIX) || !(entry.getValue() instanceof String)) continue;
            String id = entry.getKey().substring(PREFIX.length());
            try {
                JSONObject item = new JSONObject((String) entry.getValue());
                long at = item.getLong("at");
                if (at <= System.currentTimeMillis()) { cancel(app, id); continue; }
                schedule(app, id, at, item.optString("title", "AURAcalendar"), item.optString("body", "Напоминание"));
            } catch (Exception ex) { cancel(app, id); }
        }
    }
}
