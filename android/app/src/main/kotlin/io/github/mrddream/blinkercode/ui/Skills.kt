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
import androidx.compose.runtime.saveable.rememberSaveable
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
fun EmptyAction(icon: Int, title: String, text: String, action: String, onClick: () -> Unit) = Column(
    Modifier.fillMaxSize().padding(32.dp), Arrangement.spacedBy(14.dp, Alignment.CenterVertically), Alignment.CenterHorizontally,
) {
    Icon(painterResource(icon), null, Modifier.size(40.dp), MaterialTheme.colorScheme.onSurfaceVariant)
    Text(title, style = MaterialTheme.typography.titleMedium, textAlign = TextAlign.Center)
    Text(text, color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = TextAlign.Center)
    Button(onClick) { Text(action) }
}

@Composable
fun AddButton(label: String, onClick: () -> Unit) = Round(rememberVectorPainter(Icons.Default.Add), label, onClick, color = MaterialTheme.colorScheme.primary, tint = MaterialTheme.colorScheme.onPrimary)

@Composable
fun SkillsScreen(vm: AppViewModel) {
    var edit by remember { mutableStateOf<Skill?>(null) }
    val new = { edit = Skill("") }
    Screen(vm, stringResource(R.string.skills), null, lead = { BackButton { vm.tab = Tab.Settings } }, actions = { AddButton(stringResource(R.string.new_skill), new) }) {
        LaunchedEffect(Unit) { vm.loadSkills() }
        Offline(vm.offline)
        val list = vm.skills ?: return@Screen Skeleton(6, Modifier.padding(24.dp))
        if (list.isEmpty()) return@Screen EmptyAction(R.drawable.ic_skill, stringResource(R.string.no_skill), stringResource(R.string.skill_example), stringResource(R.string.create_skill), new)
        LazyColumn(contentPadding = PaddingValues(12.dp, 16.dp)) {
            items(list, { it.name }) { s ->
                val where = if (s.all) stringResource(R.string.all_projects) else if (s.projects.isEmpty()) stringResource(R.string.no_link)
                    else s.projects.joinToString(", ") { p -> vm.projects?.firstOrNull { it.slug == p }?.name ?: p }
                Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(24.dp)).clickable { edit = s }.padding(16.dp, 12.dp), Arrangement.spacedBy(16.dp)) {
                    Icon(painterResource(R.drawable.ic_skill), null, Modifier.padding(top = 2.dp).size(22.dp), MaterialTheme.colorScheme.onSurfaceVariant)
                    Column(Modifier.weight(1f), Arrangement.spacedBy(3.dp)) {
                        Text(s.name, style = MaterialTheme.typography.titleMedium)
                        Text(s.description, maxLines = 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        Text(where, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.labelMedium)
                    }
                }
            }
        }
    }
    edit?.let { SkillSheet(vm, it) { edit = null } }
}

@Composable
private fun SkillSheet(vm: AppViewModel, s: Skill, onClose: () -> Unit) = Sheet(stringResource(if (s.name.isEmpty()) R.string.new_skill else R.string.edit_skill), onClose) {
    var name by rememberSaveable { mutableStateOf(s.name) }
    var desc by rememberSaveable { mutableStateOf(s.description) }
    var body by rememberSaveable { mutableStateOf(s.body) }
    var all by rememberSaveable { mutableStateOf(s.all) }
    var picked by rememberSaveable { mutableStateOf(s.projects) }
    var confirm by remember { mutableStateOf(false) }
    Field(name, { name = it }, Modifier.fillMaxWidth(), label = stringResource(R.string.name), singleLine = true)
    Field(desc, { desc = it }, Modifier.fillMaxWidth(), label = stringResource(R.string.when_to_use), supportingText = stringResource(R.string.when_help), maxLines = 4)
    Field(body, { body = it }, Modifier.fillMaxWidth(), label = stringResource(R.string.instructions), minLines = 5, maxLines = 14)
    Toggle(stringResource(R.string.all_projects), stringResource(R.string.all_help), all) { all = it }
    if (!all) { SheetLabel(stringResource(R.string.projects)); ProjectChecks(vm, picked) { picked = it } }
    Button({ vm.saveSkill(s.name.ifEmpty { null }, Skill(name.trim(), desc.trim(), body, all, picked), onClose) }, Modifier.fillMaxWidth().height(52.dp),
        name.isNotBlank() && desc.isNotBlank() && body.isNotBlank() && !vm.busy) { Text(stringResource(R.string.save)) }
    if (s.name.isNotEmpty()) TextButton({ confirm = true }, Modifier.fillMaxWidth(), colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.error)) { Text(stringResource(R.string.delete)) }
    if (confirm) Confirm(stringResource(R.string.delete_skill), stringResource(R.string.delete_skill_text), stringResource(R.string.delete), { confirm = false }) { onClose(); vm.deleteSkill(s.name) }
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
