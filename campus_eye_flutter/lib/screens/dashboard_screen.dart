import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../config/api_config.dart';
import '../providers/app_state_provider.dart';
import '../theme/app_theme.dart';
import '../widgets/glass_card.dart';
import '../widgets/mjpeg_viewer.dart';
import '../widgets/stat_card.dart';
import '../widgets/status_chip.dart';
import 'enrollment_screen.dart';

class DashboardScreen extends StatelessWidget {
  const DashboardScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final state = Provider.of<AppStateProvider>(context);
    final stats = state.stats;

    return SingleChildScrollView(
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Banner Alert if there are security alerts
          if (stats.unresolvedAlerts > 0) ...[
            Container(
              margin: const EdgeInsets.only(bottom: 20),
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
              decoration: BoxDecoration(
                gradient: AppTheme.alertGradient,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Row(
                children: [
                  const Icon(Icons.warning_amber_rounded, color: Colors.white, size: 24),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Text(
                      "${stats.unresolvedAlerts} Security Alert(s) Require Immediate Attention!",
                      style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold, fontSize: 14),
                    ),
                  ),
                ],
              ),
            ),
          ],

          // KPI Stats Grid
          LayoutBuilder(
            builder: (context, constraints) {
              final crossAxisCount = constraints.maxWidth > 1000
                  ? 5
                  : constraints.maxWidth > 700
                      ? 3
                      : 2;
              return GridView.count(
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                crossAxisCount: crossAxisCount,
                crossAxisSpacing: 16,
                mainAxisSpacing: 16,
                childAspectRatio: 1.3,
                children: [
                  StatCard(
                    title: "Active Students",
                    value: "${stats.totalStudents}",
                    subtext: "Enrolled: ${stats.enrolledStudents}",
                    icon: Icons.school_rounded,
                    iconColor: AppTheme.cyanPrimary,
                  ),
                  StatCard(
                    title: "Active Cameras",
                    value: "${stats.activeCameras}/${stats.totalCameras}",
                    subtext: "Live Feeds Online",
                    icon: Icons.videocam_rounded,
                    iconColor: AppTheme.accentNeon,
                  ),
                  StatCard(
                    title: "Present Today",
                    value: "${stats.presentToday}",
                    subtext: "Unique Facial Scans",
                    icon: Icons.how_to_reg_rounded,
                    iconColor: AppTheme.blueSecondary,
                  ),
                  StatCard(
                    title: "Attendance Rate",
                    value: "${stats.attendanceRate}%",
                    subtext: "Campus Coverage",
                    icon: Icons.pie_chart_rounded,
                    iconColor: AppTheme.purpleAccent,
                  ),
                  StatCard(
                    title: "Unresolved Alerts",
                    value: "${stats.unresolvedAlerts}",
                    subtext: "Security Events",
                    icon: Icons.notifications_active_rounded,
                    iconColor: AppTheme.alertRed,
                  ),
                ],
              );
            },
          ),
          const SizedBox(height: 24),

          // Main Layout Content: Quick Video Feed + Recent Activity
          LayoutBuilder(
            builder: (context, constraints) {
              if (constraints.maxWidth >= 900) {
                return Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(flex: 3, child: _buildLiveSurveillanceSection(state)),
                    const SizedBox(width: 20),
                    Expanded(flex: 2, child: _buildRecentActivitySection(context, state)),
                  ],
                );
              }
              return Column(
                children: [
                  _buildLiveSurveillanceSection(state),
                  const SizedBox(height: 20),
                  _buildRecentActivitySection(context, state),
                ],
              );
            },
          ),
        ],
      ),
    );
  }

  Widget _buildLiveSurveillanceSection(AppStateProvider state) {
    final activeCam = state.cameras.isNotEmpty ? state.cameras.first : null;

    return GlassCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Row(
                children: const [
                  Icon(Icons.live_tv_rounded, color: AppTheme.cyanPrimary, size: 20),
                  SizedBox(width: 8),
                  Text(
                    "PRIMARY SECURITY FEED",
                    style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: AppTheme.textPrimary),
                  ),
                ],
              ),
              if (activeCam != null) StatusChip.active() else StatusChip.inactive(),
            ],
          ),
          const SizedBox(height: 16),
          if (activeCam != null)
            MjpegViewer(cameraId: activeCam.id, height: 320)
          else
            Container(
              height: 260,
              decoration: BoxDecoration(
                color: Colors.black,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: AppTheme.cardBorder),
              ),
              child: const Center(
                child: Text(
                  "No Active Camera Allotted",
                  style: TextStyle(color: AppTheme.textMuted, fontWeight: FontWeight.bold),
                ),
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildRecentActivitySection(BuildContext context, AppStateProvider state) {
    final recentLogs = state.attendance.take(5).toList();

    return GlassCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Row(
                children: const [
                  Icon(Icons.history_rounded, color: AppTheme.accentNeon, size: 20),
                  SizedBox(width: 8),
                  Text(
                    "RECENT FACIAL SCANS",
                    style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: AppTheme.textPrimary),
                  ),
                ],
              ),
              TextButton(
                onPressed: () {
                  Navigator.push(
                    context,
                    MaterialPageRoute(builder: (context) => const EnrollmentScreen()),
                  );
                },
                child: const Text("+ Enroll Student", style: TextStyle(color: AppTheme.cyanPrimary, fontSize: 12)),
              ),
            ],
          ),
          const SizedBox(height: 12),
          if (recentLogs.isEmpty)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 40),
              child: Center(
                child: Text("No facial attendance recorded yet today.", style: TextStyle(color: AppTheme.textMuted)),
              ),
            )
          else
            ListView.separated(
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              itemCount: recentLogs.length,
              separatorBuilder: (context, index) => const Divider(color: AppTheme.cardBorder, height: 1),
              itemBuilder: (context, index) {
                final log = recentLogs[index];
                return ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: CircleAvatar(
                    backgroundColor: AppTheme.surfaceLight,
                    backgroundImage: log.photoPath != null && log.photoPath!.isNotEmpty
                        ? NetworkImage(ApiConfig.fullImageUrl(log.photoPath))
                        : null,
                    child: log.photoPath == null || log.photoPath!.isEmpty
                        ? const Icon(Icons.person, color: AppTheme.textSecondary)
                        : null,
                  ),
                  title: Text(
                    log.studentName,
                    style: const TextStyle(color: AppTheme.textPrimary, fontWeight: FontWeight.bold, fontSize: 13),
                  ),
                  subtitle: Text(
                    "${log.rollNo} • ${log.cameraLocation}",
                    style: const TextStyle(color: AppTheme.textMuted, fontSize: 11),
                  ),
                  trailing: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                    decoration: BoxDecoration(
                      color: AppTheme.cyanPrimary.withOpacity(0.1),
                      borderRadius: BorderRadius.circular(6),
                    ),
                    child: Text(
                      "${(log.confidence * 100).toStringAsFixed(1)}%",
                      style: const TextStyle(color: AppTheme.cyanPrimary, fontWeight: FontWeight.bold, fontSize: 11),
                    ),
                  ),
                );
              },
            ),
        ],
      ),
    );
  }
}
