package io.github.mrddream.blinkercode.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.core.*
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.listSaver
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.rememberVectorPainter
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.mrddream.blinkercode.*
import io.github.mrddream.blinkercode.R
import io.github.mrddream.blinkercode.data.*
import kotlinx.coroutines.delay

@Composable
fun EmptyAction(icon: Int, title: String, text: String, action: String, onClick: () -> Unit, other: String = "", onOther: () -> Unit = {}) = Column(
    Modifier.fillMaxSize().padding(32.dp), Arrangement.spacedBy(14.dp, Alignment.CenterVertically), Alignment.CenterHorizontally,
) {
    Icon(painterResource(icon), null, Modifier.size(40.dp), MaterialTheme.colorScheme.onSurfaceVariant)
    Text(title, style = MaterialTheme.typography.titleMedium, textAlign = TextAlign.Center)
    Text(text, color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = TextAlign.Center)
    Button(onClick) { Text(action) }
    if (other.isNotEmpty()) TextButton(onOther) { Text(other) }
}

@Composable
fun AddButton(label: String, onClick: () -> Unit) = Round(rememberVectorPainter(Icons.Default.Add), label, onClick, color = MaterialTheme.colorScheme.primary, tint = MaterialTheme.colorScheme.onPrimary)

@Composable
fun SkillsScreen(vm: AppViewModel) {
    var edit by remember { mutableStateOf<Skill?>(null) }
    var add by rememberSaveable { mutableStateOf(false) }
    var query by rememberSaveable { mutableStateOf("") }
    var pick by rememberSaveable { mutableStateOf("") }
    val new = { edit = Skill("") }
    Screen(vm, stringResource(R.string.skills), null, lead = { BackButton { vm.tab = Tab.Settings } }, actions = {
        Round(painterResource(R.drawable.ic_download), stringResource(R.string.import_skills), { add = true })
        AddButton(stringResource(R.string.new_skill), new)
    }) {
        LaunchedEffect(Unit) { vm.loadSkills() }
        Offline(vm.offline)
        val list = vm.skills ?: return@Screen Skeleton(6, Modifier.padding(24.dp))
        if (list.isEmpty()) return@Screen EmptyAction(R.drawable.ic_skill, stringResource(R.string.no_skill), stringResource(R.string.skill_example), stringResource(R.string.create_skill), new, stringResource(R.string.import_skills)) { add = true }
        if (list.size > 1) QuickFilter(query, { query = it }, stringResource(R.string.filter_skills), listOf("" to stringResource(R.string.filter_everyone)) + AGENTS.map { it to agentName(it) }, pick, { id, tint -> AgentLogo(id, 20.dp, tint) }) { pick = it }
        val name = { p: String -> vm.projects?.firstOrNull { it.slug == p }?.name ?: p }
        val shown = if (list.size > 1) list.filter { s -> s.usedBy(pick) && has(query, s.name, s.description, *s.projects.map(name).toTypedArray()) } else list
        if (shown.isEmpty()) Text(stringResource(R.string.no_match), Modifier.padding(28.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
        LazyColumn(contentPadding = PaddingValues(12.dp, 16.dp)) {
            items(shown, { it.name }) { s ->
                val where = if (s.all) stringResource(R.string.all_projects) else if (s.projects.isEmpty()) stringResource(R.string.no_link) else s.projects.joinToString(", ", transform = name)
                Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(24.dp)).clickable { edit = s }.padding(16.dp, 12.dp), Arrangement.spacedBy(16.dp)) {
                    Icon(painterResource(R.drawable.ic_skill), null, Modifier.padding(top = 2.dp).size(22.dp), MaterialTheme.colorScheme.onSurfaceVariant)
                    Column(Modifier.weight(1f), Arrangement.spacedBy(3.dp)) {
                        Text(s.name, style = MaterialTheme.typography.titleMedium)
                        Text(s.description, maxLines = 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                            for (a in s.agents) NamedLogo(a, 16.dp)
                            Text(where, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.labelMedium)
                        }
                    }
                }
            }
        }
    }
    edit?.let { SkillSheet(vm, it, { edit = null; add = true }) { edit = null } }
    if (add) ImportSheet(vm) { add = false; vm.found = null }
}

/** IA et projets d'un skill : les mêmes choix pour un skill écrit ici et pour un import. */
private class Scope(agents: List<String>, all: Boolean, projects: List<String>) {
    var agents by mutableStateOf(agents.ifEmpty { AGENTS })
    var all by mutableStateOf(all)
    var projects by mutableStateOf(projects)
}
private val scopeSaver = listSaver<Scope, Any>({ listOf(it.agents, it.all, it.projects) }, { @Suppress("UNCHECKED_CAST") Scope(it[0] as List<String>, it[1] as Boolean, it[2] as List<String>) })

@Composable
private fun ScopePicker(vm: AppViewModel, s: Scope) {
    SheetLabel(stringResource(R.string.used_by))
    Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(8.dp)) {
        for (a in AGENTS) {
            val on = a in s.agents
            val name = agentName(a)
            Box(Modifier.weight(1f).height(52.dp).clip(RoundedCornerShape(20.dp)).background(if (on) MaterialTheme.colorScheme.surfaceContainerHighest else Color.Transparent)
                .border(if (on) 2.dp else 1.dp, if (on) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(20.dp))
                .toggleable(on, role = Role.Checkbox) { s.agents = if (it) AGENTS.filter { x -> x == a || x in s.agents } else s.agents - a }.semantics { contentDescription = name }, Alignment.Center) {
                Box(Modifier.alpha(if (on) 1f else .45f)) { AgentLogo(a, 24.dp) }
            }
        }
    }
    if (s.agents.isEmpty()) Text(stringResource(R.string.pick_ai), color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
    Toggle(stringResource(R.string.all_projects), stringResource(R.string.all_help), s.all) { s.all = it }
    if (!s.all) { SheetLabel(stringResource(R.string.projects)); ProjectChecks(vm, s.projects) { s.projects = it } }
}

@Composable
private fun Hint(text: String) = Text(text, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)

@Composable
private fun SkillFiles(files: List<String>) {
    if (files.isEmpty()) return
    SheetLabel(pluralStringResource(R.plurals.skill_files, files.size, files.size))
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) { for (f in files) Text(f, maxLines = 1, overflow = TextOverflow.MiddleEllipsis, fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.bodySmall) }
}

@Composable
private fun SkillSheet(vm: AppViewModel, s: Skill, onFound: () -> Unit, onClose: () -> Unit) = Sheet(stringResource(if (s.name.isEmpty()) R.string.new_skill else R.string.edit_skill), onClose) {
    var name by rememberSaveable { mutableStateOf(s.name) }
    var desc by rememberSaveable { mutableStateOf(s.description) }
    var body by rememberSaveable { mutableStateOf(s.body) }
    val scope = rememberSaveable(saver = scopeSaver) { Scope(s.agents, s.all, s.projects) }
    var confirm by remember { mutableStateOf(false) }
    Field(name, { name = it }, Modifier.fillMaxWidth(), label = stringResource(R.string.name), singleLine = true)
    if (s.name.isNotEmpty()) Hint(stringResource(R.string.skill_call, s.name) + if (BY_NAME in s.options) " " + stringResource(R.string.skill_by_name) else "")
    Field(desc, { desc = it }, Modifier.fillMaxWidth(), label = stringResource(R.string.when_to_use), supportingText = stringResource(R.string.when_help), maxLines = 4)
    Field(body, { body = it }, Modifier.fillMaxWidth(), label = stringResource(R.string.instructions), minLines = 5, maxLines = 14)
    SkillFiles(s.files)
    ScopePicker(vm, scope)
    Button({ vm.saveSkill(s.name.ifEmpty { null }, Skill(name.trim(), desc.trim(), body, scope.all, scope.projects, scope.agents), onClose) }, Modifier.fillMaxWidth().height(52.dp),
        name.isNotBlank() && desc.isNotBlank() && body.isNotBlank() && scope.agents.isNotEmpty() && !vm.busy) { Text(stringResource(R.string.save)) }
    s.source?.let { from ->
        FilledTonalButton({ vm.findSkills(from, onFound) }, Modifier.fillMaxWidth().heightIn(min = 48.dp), !vm.busy) {
            if (vm.busy) CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 3.dp) else Text(stringResource(R.string.update_from_repo), textAlign = TextAlign.Center)
        }
        Hint(stringResource(R.string.imported_from, from.url.substringAfter("://")))
    }
    if (s.name.isNotEmpty()) TextButton({ confirm = true }, Modifier.fillMaxWidth(), colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.error)) { Text(stringResource(R.string.delete)) }
    if (confirm) Confirm(stringResource(R.string.delete_skill), stringResource(R.string.delete_skill_text), stringResource(R.string.delete), { confirm = false }) { onClose(); vm.deleteSkill(s.name) }
}

/** Import : l'adresse d'abord, puis ce que contient le dépôt, à lire et à cocher. */
@Composable
private fun ImportSheet(vm: AppViewModel, onClose: () -> Unit) {
    val found = vm.found
    var text by rememberSaveable { mutableStateOf("") }
    var read by rememberSaveable { mutableStateOf<Int?>(null) }
    val s = read?.let { found?.skills?.getOrNull(it) }
    val back = when { s != null -> ({ read = null }); found != null && text.isNotEmpty() -> ({ vm.found = null }); else -> null }
    Sheet(s?.let { it.name.ifEmpty { it.path } } ?: stringResource(if (found == null) R.string.import_skills else R.string.repo_skills), onClose, back) {
        BackHandler(back != null) { back?.invoke() }
        if (found == null) {
            Field(text, { text = it.take(4_000) }, Modifier.fillMaxWidth(), label = stringResource(R.string.import_label), placeholder = "https://github.com/anthropics/skills", minLines = 3, maxLines = 8,
                keyboardOptions = KeyboardOptions(KeyboardCapitalization.None, autoCorrectEnabled = false, keyboardType = KeyboardType.Uri))
            Hint(stringResource(R.string.import_help))
            Button({ vm.findSkills(text.trim()) }, Modifier.fillMaxWidth().height(52.dp), text.isNotBlank() && !vm.busy) {
                if (vm.busy) CircularProgressIndicator(Modifier.size(22.dp), strokeWidth = 3.dp) else Text(stringResource(R.string.see_skills))
            }
            return@Sheet
        }
        var picked by rememberSaveable(found) { mutableStateOf(found.preset().toList()) }
        val scope = rememberSaveable(found, saver = scopeSaver) { Scope(found.agents, false, emptyList()) }
        if (s != null) return@Sheet FoundDetail(s)
        Surface(color = MaterialTheme.colorScheme.tertiaryContainer, shape = RoundedCornerShape(20.dp)) {
            Text(stringResource(R.string.import_warning) + if (found.plugin) " " + stringResource(R.string.import_plugin) else "", Modifier.padding(16.dp, 12.dp), MaterialTheme.colorScheme.onTertiaryContainer, style = MaterialTheme.typography.bodyMedium)
        }
        val free = found.skills.indices.filter { found.skills[it].free }
        if (found.skills.size > 2) Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween, Alignment.CenterVertically) {
            SheetLabel(pluralStringResource(R.plurals.skills_picked, picked.size, picked.size))
            TextButton({ picked = if (picked.size < free.size) free else emptyList() }) { Text(stringResource(if (picked.size < free.size) R.string.check_all else R.string.uncheck_all)) }
        }
        Column {
            for ((i, x) in found.skills.withIndex()) Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).clickable { read = i }.heightIn(min = 56.dp).padding(vertical = 4.dp), Arrangement.spacedBy(6.dp), Alignment.CenterVertically) {
                val name = x.name.ifEmpty { x.path }
                Checkbox(i in picked, { picked = if (it) picked + i else picked - i }, Modifier.semantics { contentDescription = name }, x.free)
                Column(Modifier.weight(1f)) {
                    Text(name, style = MaterialTheme.typography.bodyLarge)
                    if (x.known == "same") Text(stringResource(R.string.to_update), style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary)
                    Text(x.error.ifEmpty { if (x.known == "other") stringResource(R.string.name_taken) else x.description }, maxLines = 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall,
                        color = if (x.free) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.error)
                }
                Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, Modifier.size(22.dp), MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        // Mis à jour : il garde ses projets et ses IA, il n'y a rien à choisir
        if (picked.any { found.skills[it].known != "same" }) ScopePicker(vm, scope)
        Button({ vm.importSkills(picked.sorted().map(found.skills::get), scope.all, scope.projects, scope.agents, onClose) }, Modifier.fillMaxWidth().height(52.dp), picked.isNotEmpty() && scope.agents.isNotEmpty() && !vm.busy) {
            if (vm.busy) CircularProgressIndicator(Modifier.size(22.dp), strokeWidth = 3.dp) else Text(stringResource(R.string.import_do))
        }
    }
}

/** Un skill du dépôt, à lire avant de l'importer. */
@Composable
private fun FoundDetail(s: FoundSkill) {
    if (s.error.isNotEmpty()) Text(s.error, color = MaterialTheme.colorScheme.error)
    Text(s.description, color = MaterialTheme.colorScheme.onSurfaceVariant)
    if (s.known == "same") Hint(stringResource(R.string.import_replaces))
    if (BY_NAME in s.options) Hint(stringResource(R.string.skill_by_name))
    SkillFiles(s.files)
    if (s.body.isNotBlank()) CodeBlock(s.body, wrap = true)
}

@Composable
private fun ProjectChecks(vm: AppViewModel, picked: List<String>, onPick: (List<String>) -> Unit) {
    var query by remember { mutableStateOf("") }
    val all = vm.projects.orEmpty()
    if (all.size > 8) SearchField(query, { query = it }, stringResource(R.string.search_project), Modifier.fillMaxWidth())
    Column {
        for (p in all.filter { it.name.contains(query.trim(), true) }) {
            val on = p.slug in picked
            Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).clickable(role = Role.Checkbox) { onPick(if (on) picked - p.slug else picked + p.slug) }.heightIn(min = 52.dp).padding(8.dp, 4.dp),
                Arrangement.spacedBy(14.dp), Alignment.CenterVertically) {
                ProjectLogo(vm, p.slug, 32.dp)
                Text(p.name, Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
                Checkbox(on, null)
            }
        }
    }
}
