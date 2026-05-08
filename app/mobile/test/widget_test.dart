import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:lumora_mobile/main.dart';

void main() {
  testWidgets('shows Lumora auth screen', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: AuthScreen(api: LumoraApi(), onAuthed: (_) {}),
      ),
    );
    await tester.pump();

    expect(find.text('Lumora'), findsOneWidget);
    expect(find.text('Create account'), findsOneWidget);
  });
}
