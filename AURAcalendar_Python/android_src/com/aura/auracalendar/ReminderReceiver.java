package com.aura.auracalendar;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Build;

public class ReminderReceiver extends BroadcastReceiver {
    private static final String CHANNEL = "aura_event_reminders";

    @Override public void onReceive(Context context, Intent intent) {
        if (Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction())) {
            ReminderScheduler.restoreAfterBoot(context);
            return;
        }
        String id = intent.getStringExtra("alarm_id");
        String title = intent.getStringExtra("title");
        String body = intent.getStringExtra("body");
        if (title == null || title.trim().isEmpty()) title = "AURAcalendar";
        if (body == null || body.trim().isEmpty()) body = "Время события";

        NotificationManager manager = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (manager == null) return;
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel channel = new NotificationChannel(CHANNEL, "Напоминания AURAcalendar", NotificationManager.IMPORTANCE_HIGH);
            channel.setDescription("Напоминания о событиях календаря");
            manager.createNotificationChannel(channel);
        }
        Intent launch = context.getPackageManager().getLaunchIntentForPackage(context.getPackageName());
        PendingIntent content = null;
        if (launch != null) {
            launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            int flags = PendingIntent.FLAG_UPDATE_CURRENT;
            if (Build.VERSION.SDK_INT >= 23) flags |= PendingIntent.FLAG_IMMUTABLE;
            content = PendingIntent.getActivity(context, id == null ? 0 : (id.hashCode() & 0x7fffffff), launch, flags);
        }
        Notification.Builder builder = Build.VERSION.SDK_INT >= 26
            ? new Notification.Builder(context, CHANNEL) : new Notification.Builder(context);
        builder.setSmallIcon(android.R.drawable.ic_popup_reminder)
               .setContentTitle("AURAcalendar · напоминание")
               .setContentText(title + " — " + body)
               .setStyle(new Notification.BigTextStyle().bigText(title + " — " + body))
               .setAutoCancel(true)
               .setPriority(Notification.PRIORITY_HIGH);
        if (content != null) builder.setContentIntent(content);
        int notificationId = id == null ? (int) System.currentTimeMillis() : id.hashCode();
        manager.notify(notificationId, builder.build());
        if (id != null) ReminderScheduler.cancel(context, id);
    }
}
