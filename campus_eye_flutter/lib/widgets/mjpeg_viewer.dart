import 'dart:async';
import 'package:flutter/material.dart';
import '../config/api_config.dart';
import '../theme/app_theme.dart';

class MjpegViewer extends StatefulWidget {
  final int cameraId;
  final double? height;
  final BoxFit fit;

  const MjpegViewer({
    super.key,
    required this.cameraId,
    this.height,
    this.fit = BoxFit.cover,
  });

  @override
  State<MjpegViewer> createState() => _MjpegViewerState();
}

class _MjpegViewerState extends State<MjpegViewer> {
  late String _streamUrl;
  bool _hasError = false;
  int _refreshCounter = 0;
  Timer? _reloadTimer;

  @override
  void initState() {
    super.initState();
    _streamUrl = ApiConfig.videoFeedUrl(widget.cameraId);
  }

  @override
  void didUpdateWidget(covariant MjpegViewer oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.cameraId != widget.cameraId) {
      setState(() {
        _streamUrl = ApiConfig.videoFeedUrl(widget.cameraId);
        _hasError = false;
      });
    }
  }

  @override
  void dispose() {
    _reloadTimer?.cancel();
    super.dispose();
  }

  void _retry() {
    setState(() {
      _hasError = false;
      _refreshCounter++;
    });
  }

  @override
  Widget build(BuildContext context) {
    final fullUrl = "$_streamUrl?t=$_refreshCounter";

    return Container(
      height: widget.height,
      decoration: BoxDecoration(
        color: Colors.black,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppTheme.cardBorder),
      ),
      clipBehavior: Clip.antiAlias,
      child: Stack(
        children: [
          _hasError
              ? Center(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      const Icon(Icons.videocam_off_outlined, color: AppTheme.alertRed, size: 42),
                      const SizedBox(height: 8),
                      const Text(
                        "CAMERA FEED OFFLINE",
                        style: TextStyle(color: AppTheme.textSecondary, fontWeight: FontWeight.bold, fontSize: 13),
                      ),
                      const SizedBox(height: 12),
                      OutlinedButton.icon(
                        onPressed: _retry,
                        icon: const Icon(Icons.refresh, size: 16),
                        label: const Text("Reconnect"),
                        style: OutlinedButton.styleFrom(
                          foregroundColor: AppTheme.cyanPrimary,
                          side: const BorderSide(color: AppTheme.cyanPrimary),
                        ),
                      )
                    ],
                  ),
                )
              : Image.network(
                  fullUrl,
                  fit: widget.fit,
                  width: double.infinity,
                  height: widget.height ?? double.infinity,
                  errorBuilder: (context, error, stackTrace) {
                    WidgetsBinding.instance.addPostFrameCallback((_) {
                      if (mounted && !_hasError) {
                        setState(() => _hasError = true);
                      }
                    });
                    return const SizedBox.shrink();
                  },
                  loadingBuilder: (context, child, loadingProgress) {
                    if (loadingProgress == null) return child;
                    return const Center(
                      child: CircularProgressIndicator(color: AppTheme.cyanPrimary),
                    );
                  },
                ),
          // Live HUD Badge
          Positioned(
            top: 10,
            left: 10,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
              decoration: BoxDecoration(
                color: Colors.black.withOpacity(0.7),
                borderRadius: BorderRadius.circular(6),
                border: Border.all(color: AppTheme.cyanPrimary.withOpacity(0.4)),
              ),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Container(
                    width: 8,
                    height: 8,
                    decoration: BoxDecoration(
                      color: _hasError ? AppTheme.alertRed : AppTheme.accentNeon,
                      shape: BoxShape.circle,
                    ),
                  ),
                  const SizedBox(width: 6),
                  Text(
                    _hasError ? "OFFLINE" : "LIVE STREAM",
                    style: const TextStyle(color: Colors.white, fontSize: 10, fontWeight: FontWeight.bold, letterSpacing: 1),
                  ),
                ],
              ),
            ),
          )
        ],
      ),
    );
  }
}
