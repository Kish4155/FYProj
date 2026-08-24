import 'dart:io';
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import 'package:provider/provider.dart';
import '../providers/app_state_provider.dart';
import '../services/api_service.dart';
import '../theme/app_theme.dart';
import '../widgets/glass_card.dart';

class EnrollmentScreen extends StatefulWidget {
  const EnrollmentScreen({super.key});

  @override
  State<EnrollmentScreen> createState() => _EnrollmentScreenState();
}

class _EnrollmentScreenState extends State<EnrollmentScreen> {
  final _formKey = GlobalKey<FormState>();
  final _nameCtrl = TextEditingController();
  final _rollCtrl = TextEditingController();
  String _department = "Computer Science";
  File? _selectedImage;
  bool _isSubmitting = false;
  String? _statusMessage;
  bool _isSuccess = false;

  final ImagePicker _picker = ImagePicker();

  Future<void> _pickImage(ImageSource source) async {
    try {
      final XFile? photo = await _picker.pickImage(source: source, imageQuality: 90);
      if (photo != null) {
        setState(() {
          _selectedImage = File(photo.path);
        });
      }
    } catch (e) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text("Error selecting image: $e")),
      );
    }
  }

  Future<void> _submitEnrollment() async {
    if (!_formKey.currentState!.validate()) return;
    if (_selectedImage == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text("Please take a photo or select a face image.")),
      );
      return;
    }

    setState(() {
      _isSubmitting = true;
      _statusMessage = null;
    });

    final res = await ApiService.enrollStudent(
      name: _nameCtrl.text.trim(),
      rollNo: _rollCtrl.text.trim().toUpperCase(),
      department: _department,
      status: "Active",
      imageFile: _selectedImage,
    );

    setState(() {
      _isSubmitting = false;
      _isSuccess = res['success'] == true;
      _statusMessage = res['message'] ?? res['error'] ?? "Unknown response from server";
    });

    if (_isSuccess) {
      if (mounted) {
        Provider.of<AppStateProvider>(context, listen: false).refreshAllData();
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text("Student Face Enrollment"),
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(20),
        child: Center(
          child: Container(
            maxWidth: 600,
            child: GlassCard(
              child: Form(
                key: _formKey,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      "PYTORCH DEEP FEATURE EMBEDDING REGISTRATION",
                      style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: AppTheme.cyanPrimary, letterSpacing: 1),
                    ),
                    const SizedBox(height: 8),
                    const Text(
                      "Enroll Student Profile",
                      style: TextStyle(fontSize: 22, fontWeight: FontWeight.bold, color: AppTheme.textPrimary),
                    ),
                    const SizedBox(height: 20),

                    // Photo Selection Area
                    Center(
                      child: Column(
                        children: [
                          Container(
                            width: 160,
                            height: 160,
                            decoration: BoxDecoration(
                              color: AppTheme.surfaceLight,
                              shape: BoxShape.circle,
                              border: Border.all(color: AppTheme.cyanPrimary, width: 2),
                              image: _selectedImage != null
                                  ? DecorationImage(image: FileImage(_selectedImage!), fit: BoxFit.cover)
                                  : null,
                            ),
                            child: _selectedImage == null
                                ? const Icon(Icons.face, size: 70, color: AppTheme.textMuted)
                                : null,
                          ),
                          const SizedBox(height: 12),
                          Row(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              OutlinedButton.icon(
                                onPressed: () => _pickImage(ImageSource.camera),
                                icon: const Icon(Icons.camera_alt, size: 16),
                                label: const Text("Capture Camera"),
                              ),
                              const SizedBox(width: 12),
                              OutlinedButton.icon(
                                onPressed: () => _pickImage(ImageSource.gallery),
                                icon: const Icon(Icons.photo_library, size: 16),
                                label: const Text("Upload File"),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 24),

                    // Inputs
                    TextFormField(
                      controller: _nameCtrl,
                      decoration: const InputDecoration(labelText: "Full Student Name *"),
                      validator: (val) => val == null || val.isEmpty ? "Name is required" : null,
                    ),
                    const SizedBox(height: 16),
                    TextFormField(
                      controller: _rollCtrl,
                      decoration: const InputDecoration(labelText: "Roll Number / Student ID *"),
                      validator: (val) => val == null || val.isEmpty ? "Roll Number is required" : null,
                    ),
                    const SizedBox(height: 16),
                    DropdownButtonFormField<String>(
                      value: _department,
                      decoration: const InputDecoration(labelText: "Department"),
                      dropdownColor: AppTheme.surfaceLight,
                      items: const [
                        DropdownMenuItem(value: "Computer Science", child: Text("Computer Science")),
                        DropdownMenuItem(value: "Electrical Eng", child: Text("Electrical Eng")),
                        DropdownMenuItem(value: "Mechanical Eng", child: Text("Mechanical Eng")),
                        DropdownMenuItem(value: "Business Admin", child: Text("Business Admin")),
                      ],
                      onChanged: (val) => setState(() => _department = val!),
                    ),
                    const SizedBox(height: 24),

                    // Status Message
                    if (_statusMessage != null) ...[
                      Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: _isSuccess ? AppTheme.accentNeon.withOpacity(0.15) : AppTheme.alertRed.withOpacity(0.15),
                          borderRadius: BorderRadius.circular(8),
                          border: Border.all(color: _isSuccess ? AppTheme.accentNeon : AppTheme.alertRed),
                        ),
                        child: Row(
                          children: [
                            Icon(_isSuccess ? Icons.check_circle : Icons.error,
                                color: _isSuccess ? AppTheme.accentNeon : AppTheme.alertRed),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Text(
                                _statusMessage!,
                                style: TextStyle(
                                  color: _isSuccess ? AppTheme.accentNeon : AppTheme.alertRed,
                                  fontWeight: FontWeight.bold,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 20),
                    ],

                    // Submit Button
                    SizedBox(
                      width: double.infinity,
                      child: ElevatedButton(
                        onPressed: _isSubmitting ? null : _submitEnrollment,
                        child: _isSubmitting
                            ? const CircularProgressIndicator(color: Colors.black)
                            : const Text("Extract Facial Features & Enroll"),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
