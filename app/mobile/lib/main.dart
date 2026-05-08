import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

const apiBase = String.fromEnvironment(
  'LUMORA_API',
  defaultValue: 'http://10.0.2.2:8000/api',
);

void main() {
  runApp(const LumoraApp());
}

class LumoraApp extends StatefulWidget {
  const LumoraApp({super.key});

  @override
  State<LumoraApp> createState() => _LumoraAppState();
}

class _LumoraAppState extends State<LumoraApp> {
  final api = LumoraApi();
  bool loading = true;
  Map<String, dynamic>? user;

  @override
  void initState() {
    super.initState();
    _loadSession();
  }

  Future<void> _loadSession() async {
    await api.restoreToken();
    if (api.hasToken) {
      try {
        user = await api.me();
      } catch (_) {
        await api.logout();
      }
    }
    setState(() => loading = false);
  }

  void _setUser(Map<String, dynamic>? next) => setState(() => user = next);

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Lumora',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        brightness: Brightness.dark,
        useMaterial3: true,
        scaffoldBackgroundColor: const Color(0xFF100E11),
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFFE27E5D),
          brightness: Brightness.dark,
        ),
        fontFamily: 'Roboto',
      ),
      home: loading
          ? const SplashScreen()
          : user == null
              ? AuthScreen(api: api, onAuthed: _setUser)
              : user!['onboarded'] == true
                  ? HomeScreen(api: api, user: user!, onUserChanged: _setUser)
                  : OnboardingScreen(
                      api: api,
                      user: user!,
                      onComplete: _setUser,
                    ),
    );
  }
}

class LumoraApi {
  String? _token;
  File get _tokenFile => File('${Directory.systemTemp.path}/lumora_token.txt');

  bool get hasToken => _token != null && _token!.isNotEmpty;

  Future<void> restoreToken() async {
    if (await _tokenFile.exists()) {
      _token = (await _tokenFile.readAsString()).trim();
    }
  }

  Future<void> _saveToken(String token) async {
    _token = token;
    await _tokenFile.writeAsString(token);
  }

  Future<void> logout() async {
    _token = null;
    if (await _tokenFile.exists()) await _tokenFile.delete();
  }

  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        if (hasToken) 'Authorization': 'Bearer $_token',
      };

  Uri _uri(String path) => Uri.parse('$apiBase$path');

  Future<dynamic> _request(
    String method,
    String path, {
    Map<String, dynamic>? body,
  }) async {
    final request = http.Request(method, _uri(path));
    request.headers.addAll(_headers);
    if (body != null) request.body = jsonEncode(body);
    final streamed = await request.send();
    final response = await http.Response.fromStream(streamed);
    final data = response.body.isEmpty ? null : jsonDecode(response.body);
    if (response.statusCode >= 400) {
      final detail = data is Map ? data['detail'] : null;
      throw Exception(detail ?? 'Request failed');
    }
    return data;
  }

  Future<Map<String, dynamic>> signup(
    String name,
    String email,
    String password,
  ) async {
    final data = await _request('POST', '/auth/signup', body: {
      'name': name,
      'email': email,
      'password': password,
    });
    await _saveToken(data['token']);
    return Map<String, dynamic>.from(data['user']);
  }

  Future<Map<String, dynamic>> login(String email, String password) async {
    final data = await _request('POST', '/auth/login', body: {
      'email': email,
      'password': password,
    });
    await _saveToken(data['token']);
    return Map<String, dynamic>.from(data['user']);
  }

  Future<Map<String, dynamic>> me() async {
    final data = await _request('GET', '/auth/me');
    return Map<String, dynamic>.from(data['user']);
  }

  Future<Map<String, dynamic>> updateProfile(Map<String, dynamic> body) async {
    final data = await _request('PUT', '/profile', body: body);
    return Map<String, dynamic>.from(data['user']);
  }

  Future<List<dynamic>> discover() async {
    final data = await _request('GET', '/discover');
    return List<dynamic>.from(data['candidates'] ?? []);
  }

  Future<Map<String, dynamic>> swipe(String targetId, String action) async {
    final data = await _request('POST', '/swipe', body: {
      'target_id': targetId,
      'action': action,
    });
    return Map<String, dynamic>.from(data);
  }

  Future<List<dynamic>> matches() async {
    final data = await _request('GET', '/matches');
    return List<dynamic>.from(data['matches'] ?? []);
  }

  Future<Map<String, dynamic>> chat(String matchId) async {
    final data = await _request('GET', '/chat/$matchId');
    return Map<String, dynamic>.from(data);
  }

  Future<Map<String, dynamic>> send(String matchId, String text) async {
    final data = await _request('POST', '/chat/$matchId/send', body: {
      'text': text,
    });
    return Map<String, dynamic>.from(data['message']);
  }

  Future<List<dynamic>> suggestions(String matchId) async {
    final data = await _request('POST', '/chat/$matchId/suggest');
    return List<dynamic>.from(data['suggestions'] ?? []);
  }

  Future<Map<String, dynamic>> insights() async {
    final data = await _request('GET', '/agents/insights');
    return Map<String, dynamic>.from(data);
  }
}

class SplashScreen extends StatelessWidget {
  const SplashScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return const Scaffold(
      body: Center(child: CircularProgressIndicator()),
    );
  }
}

class AuthScreen extends StatefulWidget {
  const AuthScreen({super.key, required this.api, required this.onAuthed});

  final LumoraApi api;
  final ValueChanged<Map<String, dynamic>> onAuthed;

  @override
  State<AuthScreen> createState() => _AuthScreenState();
}

class _AuthScreenState extends State<AuthScreen> {
  final name = TextEditingController();
  final email = TextEditingController();
  final password = TextEditingController();
  bool signup = true;
  bool busy = false;

  Future<void> submit() async {
    setState(() => busy = true);
    try {
      final user = signup
          ? await widget.api.signup(name.text.trim(), email.text.trim(), password.text)
          : await widget.api.login(email.text.trim(), password.text);
      widget.onAuthed(user);
    } catch (e) {
      if (mounted) showError(context, e);
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(24),
          children: [
            const SizedBox(height: 64),
            Text('Lumora', style: Theme.of(context).textTheme.displayMedium),
            const SizedBox(height: 8),
            const Text('Multi-agent dating for genuine sparks.'),
            const SizedBox(height: 36),
            SegmentedButton<bool>(
              segments: const [
                ButtonSegment(value: true, label: Text('Sign up')),
                ButtonSegment(value: false, label: Text('Log in')),
              ],
              selected: {signup},
              onSelectionChanged: (v) => setState(() => signup = v.first),
            ),
            const SizedBox(height: 20),
            if (signup)
              TextField(
                controller: name,
                decoration: const InputDecoration(labelText: 'Name'),
              ),
            TextField(
              controller: email,
              keyboardType: TextInputType.emailAddress,
              decoration: const InputDecoration(labelText: 'Email'),
            ),
            TextField(
              controller: password,
              obscureText: true,
              decoration: const InputDecoration(labelText: 'Password'),
            ),
            const SizedBox(height: 24),
            FilledButton(
              onPressed: busy ? null : submit,
              child: Text(busy ? 'Please wait...' : signup ? 'Create account' : 'Log in'),
            ),
          ],
        ),
      ),
    );
  }
}

class OnboardingScreen extends StatefulWidget {
  const OnboardingScreen({
    super.key,
    required this.api,
    required this.user,
    required this.onComplete,
  });

  final LumoraApi api;
  final Map<String, dynamic> user;
  final ValueChanged<Map<String, dynamic>> onComplete;

  @override
  State<OnboardingScreen> createState() => _OnboardingScreenState();
}

class _OnboardingScreenState extends State<OnboardingScreen> {
  final bio = TextEditingController();
  final photo = TextEditingController();
  String gender = 'female';
  String lookingFor = 'any';
  String mood = 'curious';
  int age = 25;
  bool busy = false;
  final interests = <String>{'books', 'travel', 'coffee'};

  Future<void> finish() async {
    setState(() => busy = true);
    try {
      final user = await widget.api.updateProfile({
        'name': widget.user['name'],
        'age': age,
        'gender': gender,
        'looking_for': lookingFor,
        'bio': bio.text.trim().isEmpty ? 'Here to meet someone thoughtful.' : bio.text.trim(),
        'interests': interests.toList(),
        'mood': mood,
        'photos': [
          photo.text.trim().isEmpty
              ? 'https://images.pexels.com/photos/2911345/pexels-photo-2911345.jpeg'
              : photo.text.trim()
        ],
        'onboarded': true,
      });
      widget.onComplete(user);
    } catch (e) {
      if (mounted) showError(context, e);
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final pool = ['books', 'travel', 'coffee', 'music', 'hiking', 'cinema', 'tech', 'art'];
    return Scaffold(
      appBar: AppBar(title: const Text('Create profile')),
      body: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          Text('Tell Lumora about you', style: Theme.of(context).textTheme.headlineMedium),
          const SizedBox(height: 20),
          DropdownButtonFormField<int>(
            initialValue: age,
            decoration: const InputDecoration(labelText: 'Age'),
            items: List.generate(82, (i) => i + 18)
                .map((v) => DropdownMenuItem(value: v, child: Text('$v')))
                .toList(),
            onChanged: (v) => setState(() => age = v ?? age),
          ),
          DropdownButtonFormField<String>(
            initialValue: gender,
            decoration: const InputDecoration(labelText: 'I am'),
            items: ['female', 'male', 'non-binary']
                .map((v) => DropdownMenuItem(value: v, child: Text(v)))
                .toList(),
            onChanged: (v) => setState(() => gender = v ?? gender),
          ),
          DropdownButtonFormField<String>(
            initialValue: lookingFor,
            decoration: const InputDecoration(labelText: 'Looking for'),
            items: ['female', 'male', 'any']
                .map((v) => DropdownMenuItem(value: v, child: Text(v)))
                .toList(),
            onChanged: (v) => setState(() => lookingFor = v ?? lookingFor),
          ),
          const SizedBox(height: 16),
          Wrap(
            spacing: 8,
            children: pool
                .map(
                  (i) => FilterChip(
                    label: Text(i),
                    selected: interests.contains(i),
                    onSelected: (_) => setState(() {
                      interests.contains(i) ? interests.remove(i) : interests.add(i);
                    }),
                  ),
                )
                .toList(),
          ),
          TextField(
            controller: bio,
            minLines: 3,
            maxLines: 5,
            decoration: const InputDecoration(labelText: 'Bio'),
          ),
          TextField(
            controller: photo,
            decoration: const InputDecoration(labelText: 'Photo URL'),
          ),
          const SizedBox(height: 24),
          FilledButton(
            onPressed: busy ? null : finish,
            child: Text(busy ? 'Saving...' : 'Enter Lumora'),
          ),
        ],
      ),
    );
  }
}

class HomeScreen extends StatefulWidget {
  const HomeScreen({
    super.key,
    required this.api,
    required this.user,
    required this.onUserChanged,
  });

  final LumoraApi api;
  final Map<String, dynamic> user;
  final ValueChanged<Map<String, dynamic>?> onUserChanged;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  int tab = 0;

  @override
  Widget build(BuildContext context) {
    final pages = [
      DiscoverPage(api: widget.api),
      MatchesPage(api: widget.api, user: widget.user),
      InsightsPage(api: widget.api),
      ProfilePage(api: widget.api, user: widget.user, onChanged: widget.onUserChanged),
    ];
    return Scaffold(
      body: pages[tab],
      bottomNavigationBar: NavigationBar(
        selectedIndex: tab,
        onDestinationSelected: (v) => setState(() => tab = v),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.local_fire_department), label: 'Discover'),
          NavigationDestination(icon: Icon(Icons.favorite), label: 'Matches'),
          NavigationDestination(icon: Icon(Icons.insights), label: 'Insights'),
          NavigationDestination(icon: Icon(Icons.person), label: 'Profile'),
        ],
      ),
    );
  }
}

class DiscoverPage extends StatefulWidget {
  const DiscoverPage({super.key, required this.api});

  final LumoraApi api;

  @override
  State<DiscoverPage> createState() => _DiscoverPageState();
}

class _DiscoverPageState extends State<DiscoverPage> {
  List<dynamic> cards = [];
  bool loading = true;

  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load() async {
    setState(() => loading = true);
    try {
      cards = await widget.api.discover();
    } catch (e) {
      if (mounted) showError(context, e);
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  Future<void> act(String action) async {
    if (cards.isEmpty) return;
    final target = Map<String, dynamic>.from(cards.first);
    try {
      final result = await widget.api.swipe(target['id'], action);
      setState(() => cards.removeAt(0));
      if (result['matched'] == true && mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text("It's a match with ${target['name']}")),
        );
      }
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  @override
  Widget build(BuildContext context) {
    final card = cards.isEmpty ? null : Map<String, dynamic>.from(cards.first);
    final photo = (card?['photos'] as List?)?.firstOrNull;
    return Scaffold(
      appBar: AppBar(title: const Text('Discover'), actions: [
        IconButton(onPressed: load, icon: const Icon(Icons.refresh)),
      ]),
      body: loading
          ? const Center(child: CircularProgressIndicator())
          : card == null
              ? const Center(child: Text('No new sparks yet.'))
              : Padding(
                  padding: const EdgeInsets.all(20),
                  child: Column(
                    children: [
                      Expanded(
                        child: ClipRRect(
                          borderRadius: BorderRadius.circular(28),
                          child: Stack(
                            fit: StackFit.expand,
                            children: [
                              Image.network(
                                photo ?? '',
                                fit: BoxFit.cover,
                                errorBuilder: (context, error, stackTrace) =>
                                    Container(color: Colors.white10),
                              ),
                              DecoratedBox(
                                decoration: BoxDecoration(
                                  gradient: LinearGradient(
                                    begin: Alignment.topCenter,
                                    end: Alignment.bottomCenter,
                                    colors: [Colors.transparent, Colors.black.withValues(alpha: 0.9)],
                                  ),
                                ),
                              ),
                              Positioned(
                                left: 20,
                                right: 20,
                                bottom: 20,
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      '${card['name']}, ${card['age'] ?? ''}',
                                      style: Theme.of(context).textTheme.displaySmall,
                                    ),
                                    Text(card['bio'] ?? ''),
                                    const SizedBox(height: 8),
                                    Text('${card['compatibility'] ?? 70}% match'),
                                  ],
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                      const SizedBox(height: 20),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          FloatingActionButton(
                            heroTag: 'pass',
                            onPressed: () => act('pass'),
                            child: const Icon(Icons.close),
                          ),
                          const SizedBox(width: 28),
                          FloatingActionButton.large(
                            heroTag: 'like',
                            onPressed: () => act('like'),
                            child: const Icon(Icons.favorite),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
    );
  }
}

class MatchesPage extends StatefulWidget {
  const MatchesPage({super.key, required this.api, required this.user});

  final LumoraApi api;
  final Map<String, dynamic> user;

  @override
  State<MatchesPage> createState() => _MatchesPageState();
}

class _MatchesPageState extends State<MatchesPage> {
  List<dynamic> matches = [];
  bool loading = true;

  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load() async {
    try {
      matches = await widget.api.matches();
    } catch (e) {
      if (mounted) showError(context, e);
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Matches')),
      body: loading
          ? const Center(child: CircularProgressIndicator())
          : matches.isEmpty
              ? const Center(child: Text('Like profiles to start matching.'))
              : ListView.builder(
                  itemCount: matches.length,
                  itemBuilder: (context, i) {
                    final match = Map<String, dynamic>.from(matches[i]);
                    final user = Map<String, dynamic>.from(match['user']);
                    return ListTile(
                      leading: const CircleAvatar(child: Icon(Icons.person)),
                      title: Text(user['name'] ?? 'Match'),
                      subtitle: Text(match['last_message']?['text'] ?? 'Say hello'),
                      onTap: () => Navigator.of(context).push(MaterialPageRoute(
                        builder: (_) => ChatPage(
                          api: widget.api,
                          matchId: match['match_id'],
                          me: widget.user,
                        ),
                      )),
                    );
                  },
                ),
    );
  }
}

class ChatPage extends StatefulWidget {
  const ChatPage({super.key, required this.api, required this.matchId, required this.me});

  final LumoraApi api;
  final String matchId;
  final Map<String, dynamic> me;

  @override
  State<ChatPage> createState() => _ChatPageState();
}

class _ChatPageState extends State<ChatPage> {
  final text = TextEditingController();
  Map<String, dynamic>? other;
  List<dynamic> messages = [];

  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load() async {
    try {
      final data = await widget.api.chat(widget.matchId);
      setState(() {
        other = Map<String, dynamic>.from(data['other_user']);
        messages = List<dynamic>.from(data['messages'] ?? []);
      });
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> send() async {
    final value = text.text.trim();
    if (value.isEmpty) return;
    try {
      final message = await widget.api.send(widget.matchId, value);
      setState(() {
        messages.add(message);
        text.clear();
      });
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(other?['name'] ?? 'Chat')),
      body: Column(
        children: [
          Expanded(
            child: ListView.builder(
              padding: const EdgeInsets.all(12),
              itemCount: messages.length,
              itemBuilder: (context, i) {
                final msg = Map<String, dynamic>.from(messages[i]);
                final mine = msg['sender_id'] == widget.me['id'];
                return Align(
                  alignment: mine ? Alignment.centerRight : Alignment.centerLeft,
                  child: Card(
                    color: mine ? Theme.of(context).colorScheme.primary : Colors.white10,
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Text(msg['text'] ?? ''),
                    ),
                  ),
                );
              },
            ),
          ),
          SafeArea(
            child: Padding(
              padding: const EdgeInsets.all(8),
              child: Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: text,
                      decoration: const InputDecoration(hintText: 'Message'),
                    ),
                  ),
                  IconButton(onPressed: send, icon: const Icon(Icons.send)),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class InsightsPage extends StatefulWidget {
  const InsightsPage({super.key, required this.api});

  final LumoraApi api;

  @override
  State<InsightsPage> createState() => _InsightsPageState();
}

class _InsightsPageState extends State<InsightsPage> {
  Map<String, dynamic>? data;

  @override
  void initState() {
    super.initState();
    widget.api.insights().then((v) {
      if (mounted) setState(() => data = v);
    }).catchError((e) {
      if (mounted) showError(context, e);
    });
  }

  @override
  Widget build(BuildContext context) {
    final d = data;
    return Scaffold(
      appBar: AppBar(title: const Text('Insights')),
      body: d == null
          ? const Center(child: CircularProgressIndicator())
          : GridView.count(
              padding: const EdgeInsets.all(20),
              crossAxisCount: 2,
              children: [
                StatTile('Likes', '${d['likes_sent']}'),
                StatTile('Matches', '${d['matches']}'),
                StatTile('Rate', '${d['match_rate']}%'),
                StatTile('Messages', '${d['messages_sent']}'),
              ],
            ),
    );
  }
}

class StatTile extends StatelessWidget {
  const StatTile(this.label, this.value, {super.key});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(value, style: Theme.of(context).textTheme.headlineLarge),
            Text(label),
          ],
        ),
      ),
    );
  }
}

class ProfilePage extends StatelessWidget {
  const ProfilePage({
    super.key,
    required this.api,
    required this.user,
    required this.onChanged,
  });

  final LumoraApi api;
  final Map<String, dynamic> user;
  final ValueChanged<Map<String, dynamic>?> onChanged;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Profile')),
      body: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          Text(user['name'] ?? 'Lumora user', style: Theme.of(context).textTheme.headlineMedium),
          const SizedBox(height: 8),
          Text(user['bio'] ?? ''),
          const SizedBox(height: 24),
          FilledButton.tonal(
            onPressed: () async {
              await api.logout();
              onChanged(null);
            },
            child: const Text('Sign out'),
          ),
        ],
      ),
    );
  }
}

void showError(BuildContext context, Object error) {
  if (!context.mounted) return;
  ScaffoldMessenger.of(context).showSnackBar(
    SnackBar(content: Text(error.toString().replaceFirst('Exception: ', ''))),
  );
}
