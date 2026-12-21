<template>
  <div class="persona-evolution-view">
    <ComponentDisabled
      :status="status"
      :error="componentError"
      :error-type="errorType"
      component-name="人格自迭代"
      show-retry
      @retry="refreshState"
    >
      <v-card color="surface" variant="flat" class="iris-hero-card persona-hero mb-3">
        <v-card-text class="pa-4 pa-sm-5">
          <div class="persona-hero__layout">
            <div class="persona-hero__heading">
              <div class="persona-hero__icon" aria-hidden="true">
                <v-icon icon="mdi-account-cog" color="primary" size="28" />
              </div>
              <div>
                <h1 class="persona-hero__title">人格自迭代</h1>
                <p class="persona-hero__subtitle">
                  让 Persona 从真实对话中持续学习。创建任务并选择学习范围，达到条件后系统会安全生成新版本。
                </p>
              </div>
            </div>
            <div class="persona-hero__actions">
              <v-btn
                variant="outlined"
                size="large"
                prepend-icon="mdi-account-switch"
                @click="cloneDialog = true"
              >
                克隆 default
              </v-btn>
              <v-btn
                color="primary"
                variant="flat"
                size="large"
                prepend-icon="mdi-plus"
                class="persona-create-btn"
                @click="openCreate"
              >
                新建迭代任务
              </v-btn>
              <v-tooltip text="刷新数据" location="bottom">
                <template #activator="{ props }">
                  <v-btn
                    v-bind="props"
                    icon="mdi-refresh"
                    variant="text"
                    size="small"
                    aria-label="刷新数据"
                    :loading="loading"
                    @click="loadAll"
                  />
                </template>
              </v-tooltip>
            </div>
          </div>
          <div class="persona-safety-note mt-4">
            <v-icon icon="mdi-shield-check" color="primary" size="18" />
            <span>
              群和用户范围只决定学习语料来源，不改变 Persona 的会话适用范围。默认仅维护
              <code>IRIS_EVOLUTION</code> 受控区块；每次修改都保留完整快照并可非破坏性回滚。
            </span>
          </div>
        </v-card-text>
      </v-card>

      <v-row class="mb-1">
        <v-col cols="6" md="3">
          <div class="iris-stat-box">
            <div class="iris-stat-value">{{ jobs.length }}</div>
            <div class="iris-stat-label">迭代任务</div>
          </div>
        </v-col>
        <v-col cols="6" md="3">
          <div class="iris-stat-box">
            <div class="iris-stat-value">{{ activeJobs }}</div>
            <div class="iris-stat-label">正常运行</div>
          </div>
        </v-col>
        <v-col cols="6" md="3">
          <div class="iris-stat-box">
            <div class="iris-stat-value">{{ pendingCandidates }}</div>
            <div class="iris-stat-label">当前任务待审批</div>
          </div>
        </v-col>
        <v-col cols="6" md="3">
          <div class="iris-stat-box">
            <div class="iris-stat-value">{{ sampleStats?.total ?? 0 }}</div>
            <div class="iris-stat-label">有效语料</div>
          </div>
        </v-col>
      </v-row>

      <v-tabs v-model="tab" color="primary" class="mb-3">
        <v-tab value="jobs">任务与版本</v-tab>
        <v-tab value="samples">语料统计</v-tab>
      </v-tabs>

      <v-window v-model="tab">
        <v-window-item value="jobs">
          <v-card
            v-if="loading && !jobs.length"
            color="surface"
            variant="flat"
            class="iris-card"
          >
            <v-skeleton-loader type="article, actions" />
          </v-card>

          <v-card
            v-else-if="!jobs.length"
            color="surface"
            variant="flat"
            class="iris-card persona-onboarding-card"
          >
            <v-row no-gutters>
              <v-col cols="12" md="7" class="pa-5 pa-sm-6">
                <div class="text-h6 font-weight-bold mb-1">从一个迭代任务开始</div>
                <p class="text-body-2 text-medium-emphasis mb-5">
                  任务会把“学习哪些对话、如何改写 Persona、何时发布”绑定在一起。配置一次，后续可自动运行。
                </p>
                <div class="persona-onboarding-steps">
                  <div class="persona-onboarding-step">
                    <span class="persona-onboarding-step__index">1</span>
                    <div>
                      <div class="font-weight-medium">准备具名 Persona</div>
                      <div class="text-body-2 text-medium-emphasis">已有 Persona 可直接选择；没有时先克隆 default。</div>
                    </div>
                  </div>
                  <div class="persona-onboarding-step">
                    <span class="persona-onboarding-step__index">2</span>
                    <div>
                      <div class="font-weight-medium">设置学习范围与迭代方向</div>
                      <div class="text-body-2 text-medium-emphasis">选择群、用户和审批方式，默认配置适合首次使用。</div>
                    </div>
                  </div>
                  <div class="persona-onboarding-step">
                    <span class="persona-onboarding-step__index">3</span>
                    <div>
                      <div class="font-weight-medium">等待语料积累或手动运行</div>
                      <div class="text-body-2 text-medium-emphasis">每次变更都会生成版本，可审批、查看差异和回滚。</div>
                    </div>
                  </div>
                </div>
              </v-col>

              <v-col cols="12" md="5" class="persona-onboarding-cta pa-5 pa-sm-6">
                <div class="persona-onboarding-cta__icon mb-4" aria-hidden="true">
                  <v-icon icon="mdi-lightning-bolt" size="28" />
                </div>

                <template v-if="personasDegraded">
                  <div class="text-h6 font-weight-bold">暂时无法读取 Persona</div>
                  <div class="text-body-2 text-medium-emphasis mt-2 mb-5">
                    PersonaManager 当前不可用，请刷新后再创建任务。
                  </div>
                  <v-btn color="primary" variant="flat" size="large" block prepend-icon="mdi-refresh" @click="loadAll">
                    刷新重试
                  </v-btn>
                </template>

                <template v-else-if="iterablePersonas.length">
                  <div class="text-h6 font-weight-bold">创建第一个迭代任务</div>
                  <div class="text-body-2 text-medium-emphasis mt-2 mb-5">
                    已检测到 {{ iterablePersonas.length }} 个可用 Persona。推荐先使用“受控区块 + 自动发布”的默认配置。
                  </div>
                  <v-btn color="primary" variant="flat" size="large" block prepend-icon="mdi-plus" @click="openCreate">
                    开始创建
                  </v-btn>
                  <v-btn variant="text" size="small" class="mt-2" block prepend-icon="mdi-account-switch" @click="cloneDialog = true">
                    或克隆 default
                  </v-btn>
                </template>

                <template v-else>
                  <div class="text-h6 font-weight-bold">先准备具名 Persona</div>
                  <div class="text-body-2 text-medium-emphasis mt-2 mb-5">
                    当前没有可迭代的 Persona。先克隆 default，完成后即可创建任务。
                  </div>
                  <v-btn color="primary" variant="flat" size="large" block prepend-icon="mdi-account-switch" @click="cloneDialog = true">
                    克隆 default
                  </v-btn>
                </template>
              </v-col>
            </v-row>
          </v-card>

          <v-row v-else>
            <v-col cols="12" lg="4" xl="3">
              <v-card color="surface" variant="flat" class="iris-card job-list-card">
                <v-card-title class="iris-section-title job-list-title">
                  <v-icon icon="mdi-file-tree" color="primary" />
                  任务
                  <v-spacer />
                  <v-btn
                    color="primary"
                    variant="tonal"
                    size="small"
                    prepend-icon="mdi-plus"
                    @click="openCreate"
                  >
                    新建
                  </v-btn>
                </v-card-title>
                <v-divider />
                <v-list v-if="jobs.length" class="iris-list pa-2" density="compact">
                  <v-list-item
                    v-for="job in jobs"
                    :key="job.id"
                    :active="job.id === selectedJobId"
                    rounded="lg"
                    @click="selectJob(job.id)"
                  >
                    <v-list-item-title class="font-weight-medium">
                      {{ job.name || job.persona_id }}
                    </v-list-item-title>
                    <v-list-item-subtitle>{{ job.persona_id }}</v-list-item-subtitle>
                    <template #append>
                      <v-chip size="x-small" variant="tonal" :color="jobStatusColor(job.status)">
                        {{ jobStatusLabel(job.status) }}
                      </v-chip>
                    </template>
                    <div class="text-caption text-medium-emphasis mt-1">
                      新语料 {{ job.sample_new }} / {{ job.trigger_sample_count }} · 总计 {{ job.sample_total }}
                    </div>
                    <v-progress-linear
                      :model-value="Math.min(100, job.sample_new / Math.max(1, job.trigger_sample_count) * 100)"
                      height="3"
                      rounded
                      color="primary"
                      class="mt-1"
                    />
                  </v-list-item>
                </v-list>
                <div v-else class="iris-empty-state py-8">
                  <v-icon icon="mdi-file-tree" size="48" />
                  <div class="iris-empty-state__title">暂无任务</div>
                  <div class="iris-empty-state__desc">先创建一个具名 Persona 的迭代任务</div>
                </div>
              </v-card>
            </v-col>

            <v-col cols="12" lg="8" xl="9">
              <template v-if="selectedJob">
                <v-card color="surface" variant="flat" class="iris-card mb-3">
                  <v-card-title class="d-flex align-center iris-section-title">
                    <v-icon icon="mdi-account-cog" color="primary" />
                    {{ selectedJob.name || selectedJob.persona_id }}
                    <v-chip size="small" variant="tonal" class="ml-2" :color="jobStatusColor(selectedJob.status)">
                      {{ jobStatusLabel(selectedJob.status) }}
                    </v-chip>
                    <v-spacer />
                    <v-btn size="small" variant="text" prepend-icon="mdi-pencil" @click="openEdit">编辑</v-btn>
                    <v-btn
                      v-if="selectedJob.status === 'active'"
                      size="small"
                      variant="tonal"
                      prepend-icon="mdi-pause"
                      @click="confirmJobAction('pause')"
                    >暂停</v-btn>
                    <v-btn
                      v-else-if="selectedJob.status !== 'conflict'"
                      size="small"
                      variant="tonal"
                      prepend-icon="mdi-play"
                      @click="confirmJobAction('resume')"
                    >恢复</v-btn>
                    <v-btn
                      color="primary"
                      size="small"
                      variant="tonal"
                      prepend-icon="mdi-play"
                      class="ml-2"
                      :loading="actionLoading"
                      :disabled="selectedJob.status !== 'active'"
                      @click="confirmJobAction('run')"
                    >立即迭代</v-btn>
                  </v-card-title>
                  <v-card-text>
                    <v-alert
                      v-if="selectedJob.status === 'conflict'"
                      type="warning"
                      variant="tonal"
                      density="compact"
                      class="mb-3"
                    >
                      检测到 AstrBot 侧外部编辑，自动流程已停止。
                      <v-btn size="small" color="warning" variant="tonal" class="ml-2" @click="confirmJobAction('adopt')">
                        采纳当前 Persona 为新基线
                      </v-btn>
                    </v-alert>
                    <v-row dense>
                      <v-col cols="12" sm="6" md="3">
                        <div class="iris-info-row"><span class="iris-info-row__label">Persona</span><span>{{ selectedJob.persona_id }}</span></div>
                      </v-col>
                      <v-col cols="12" sm="6" md="3">
                        <div class="iris-info-row"><span class="iris-info-row__label">编辑范围</span><span>{{ editModeLabel(selectedJob.edit_mode) }}</span></div>
                      </v-col>
                      <v-col cols="12" sm="6" md="3">
                        <div class="iris-info-row"><span class="iris-info-row__label">审批</span><span>{{ selectedJob.approval_mode === 'auto' ? '自动发布' : '人工审批' }}</span></div>
                      </v-col>
                      <v-col cols="12" sm="6" md="3">
                        <div class="iris-info-row"><span class="iris-info-row__label">上次成功</span><span>{{ formatTime(selectedJob.last_success_at) }}</span></div>
                        <v-btn
                          size="small"
                          class="mt-2"
                          variant="tonal"
                          :prepend-icon="showFailedRecords ? 'mdi-filter-remove' : 'mdi-eye-outline'"
                          :title="showFailedRecords ? '隐藏失败记录' : '显示失败记录'"
                          @click="showFailedRecords = !showFailedRecords"
                        >
                          {{ showFailedRecords ? '隐藏失败记录' : `显示失败记录 (${failedRecordCount})` }}
                        </v-btn>
                      </v-col>
                    </v-row>
                    <div class="d-flex flex-wrap ga-2 mt-3">
                      <v-chip size="small" variant="tonal">目标：{{ goalName(selectedJob.goal_preset_id) }}</v-chip>
                      <v-chip size="small" variant="tonal">群：{{ groupScopeSummary(selectedJob.source_group_ids) }}</v-chip>
                      <v-chip size="small" variant="tonal">用户：{{ scopeLabel(selectedJob.source_user_ids) }}</v-chip>
                      <v-chip size="small" :variant="jobIncludesPrivate(selectedJob) ? 'flat' : 'tonal'" :color="jobIncludesPrivate(selectedJob) ? 'primary' : undefined">
                        私聊：{{ jobIncludesPrivate(selectedJob) ? '包含' : '不包含' }}
                      </v-chip>
                      <v-chip size="small" variant="tonal">触发：{{ selectedJob.trigger_sample_count }} 条 + {{ selectedJob.min_interval_hours }} 小时</v-chip>
                      <v-chip v-if="selectedJob.consecutive_failures" size="small" color="error" variant="tonal">
                        连续失败 {{ selectedJob.consecutive_failures }} 次
                      </v-chip>
                    </div>
                  </v-card-text>
                </v-card>

                <v-card color="surface" variant="flat" class="iris-card mb-3">
                  <v-card-title class="iris-section-title">
                    <v-icon icon="mdi-clock-outline" color="primary" />
                    最近运行
                  </v-card-title>
                  <v-table v-if="visibleRuns.length" density="compact" class="iris-table">
                    <thead><tr><th>时间</th><th>触发</th><th>状态</th><th>语料</th><th>Token</th><th>结果</th></tr></thead>
                    <tbody>
                      <tr v-for="run in visibleRuns" :key="run.id">
                        <td>{{ formatTime(run.started_at) }}</td>
                        <td>{{ run.trigger_type === 'manual' ? '手动' : '自动' }}</td>
                        <td><v-chip size="x-small" variant="tonal" :color="run.status === 'success' ? 'success' : run.status === 'failed' ? 'error' : 'info'">{{ run.status }}</v-chip></td>
                        <td>{{ run.selected_count }} / {{ run.eligible_count }}</td>
                        <td>{{ run.analysis_tokens + run.generation_tokens + run.review_tokens }}</td>
                        <td class="run-result" :title="run.error_message || ''">{{ run.error_code || '—' }}</td>
                      </tr>
                    </tbody>
                  </v-table>
                  <div v-else-if="runs.length" class="text-body-2 text-medium-emphasis pa-4">
                    暂无成功运行记录（已隐藏 {{ failedRunCount }} 条失败记录）
                  </div>
                  <div v-else class="text-body-2 text-medium-emphasis pa-4">暂无运行记录</div>
                </v-card>

                <v-card color="surface" variant="flat" class="iris-card">
                  <v-card-title class="d-flex align-center iris-section-title">
                    <v-icon icon="mdi-backup-restore" color="primary" />
                    Revision 时间线
                    <v-spacer />
                    <span class="text-caption text-medium-emphasis">{{ visibleRevisions.length }} 个版本</span>
                  </v-card-title>
                  <v-divider />
                  <v-expansion-panels v-if="visibleRevisions.length" variant="accordion" class="revision-panels pa-2">
                    <v-expansion-panel v-for="revision in visibleRevisions" :key="revision.id">
                      <v-expansion-panel-title>
                        <div class="d-flex align-center flex-wrap ga-2 w-100 pr-3">
                          <span class="font-weight-medium">v{{ revision.version }}</span>
                          <v-chip size="x-small" variant="tonal" :color="revisionStatusColor(revision.status)">
                            {{ revisionStatusLabel(revision.status) }}
                          </v-chip>
                          <span class="text-caption text-medium-emphasis">{{ formatTime(revision.created_at) }}</span>
                          <span v-if="revision.change_summary?.length" class="revision-summary text-body-2">
                            {{ revision.change_summary.join('；') }}
                          </span>
                        </div>
                      </v-expansion-panel-title>
                      <v-expansion-panel-text>
                        <div class="d-flex flex-wrap ga-2 mb-3">
                          <v-btn
                            v-if="revision.status === 'candidate'"
                            color="success"
                            variant="tonal"
                            size="small"
                            prepend-icon="mdi-check"
                            @click="confirmRevisionAction('approve', revision)"
                          >批准并发布</v-btn>
                          <v-btn
                            v-if="revision.status === 'candidate'"
                            color="error"
                            variant="tonal"
                            size="small"
                            prepend-icon="mdi-close"
                            @click="openReject(revision)"
                          >拒绝</v-btn>
                          <v-btn
                            v-if="canRollback(revision)"
                            color="warning"
                            variant="tonal"
                            size="small"
                            prepend-icon="mdi-backup-restore"
                            @click="confirmRevisionAction('rollback', revision)"
                          >回滚到此版本</v-btn>
                        </div>
                        <v-alert v-if="revision.decision_reason" type="info" variant="tonal" density="compact" class="mb-3">
                          {{ revision.decision_reason }}
                        </v-alert>
                        <div v-if="revision.rationale" class="text-body-2 mb-3">
                          <strong>迭代理由：</strong>{{ revision.rationale }}
                        </div>
                        <GraphemeDiff :before="revision.base_prompt || ''" :after="revision.result_prompt || ''" />
                      </v-expansion-panel-text>
                    </v-expansion-panel>
                  </v-expansion-panels>
                  <div v-else class="iris-empty-state py-8">
                    <v-icon icon="mdi-backup-restore" size="48" />
                    <div class="iris-empty-state__title">{{ revisions.length ? '暂无有效人格版本' : '尚无人格版本' }}</div>
                    <div v-if="failedRevisionCount" class="text-caption text-medium-emphasis mt-1">
                      已隐藏 {{ failedRevisionCount }} 条失败版本，可点击「显示失败记录」查看
                    </div>
                  </div>
                </v-card>
              </template>
              <v-card v-else color="surface" variant="flat" class="iris-card">
                <div class="iris-empty-state">
                  <v-icon icon="mdi-hand-pointing-up" size="56" />
                  <div class="iris-empty-state__title">选择一个任务查看详情</div>
                </div>
              </v-card>
            </v-col>
          </v-row>
        </v-window-item>

        <v-window-item value="samples">
          <v-card color="surface" variant="flat" class="iris-card mb-3">
            <v-card-title class="d-flex align-center iris-section-title">
              <v-icon icon="mdi-chart-box" color="primary" />
              语料分布（不展示原文）
              <v-spacer />
              <v-btn color="error" variant="tonal" size="small" prepend-icon="mdi-delete-sweep-outline" @click="confirmClearSamples({})">
                清空全部
              </v-btn>
            </v-card-title>
            <v-card-text>
              <v-alert type="info" variant="tonal" density="compact" class="mb-3">
                此处只显示脱敏语料的计数与分布。删除语料不会删除 Revision 快照，也不会破坏回滚能力。
              </v-alert>
              <v-row>
                <v-col cols="12" md="6">
                  <div class="text-subtitle-1 font-weight-medium mb-2">按群</div>
                  <v-table density="compact" class="iris-table">
                    <thead><tr><th>群</th><th>数量</th><th></th></tr></thead>
                    <tbody>
                      <tr v-for="row in sampleStats?.by_group || []" :key="row.group_id">
                        <td>{{ row.group_name || row.group_id }}</td><td>{{ row.count }}</td>
                        <td class="text-right"><v-btn icon="mdi-delete-outline" size="x-small" variant="text" color="error" @click="confirmClearSamples({ group_id: row.group_id })" /></td>
                      </tr>
                    </tbody>
                  </v-table>
                </v-col>
                <v-col cols="12" md="6">
                  <div class="text-subtitle-1 font-weight-medium mb-2">按用户</div>
                  <v-table density="compact" class="iris-table">
                    <thead><tr><th>用户</th><th>数量</th><th></th></tr></thead>
                    <tbody>
                      <tr v-for="row in sampleStats?.by_user || []" :key="row.user_id">
                        <td>{{ row.user_name || row.user_id }}</td><td>{{ row.count }}</td>
                        <td class="text-right"><v-btn icon="mdi-delete-outline" size="x-small" variant="text" color="error" @click="confirmClearSamples({ user_id: row.user_id })" /></td>
                      </tr>
                    </tbody>
                  </v-table>
                </v-col>
              </v-row>
            </v-card-text>
          </v-card>
        </v-window-item>
      </v-window>
    </ComponentDisabled>

    <v-dialog
      v-model="jobDialog"
      max-width="820"
      persistent
      scrollable
      class="iris-dialog persona-job-dialog"
    >
      <v-card class="persona-job-dialog__card">
        <!-- 固定标题栏：关闭按钮 40px 热区，图标 on-surface-variant -->
        <v-card-title class="persona-job-dialog__title">
          <v-icon icon="mdi-account-cog" color="primary" class="persona-job-dialog__title-icon" aria-hidden="true" />
          <div class="persona-job-dialog__title-block">
            <span class="persona-job-dialog__title-text">{{ editingJobId ? '编辑迭代任务' : '新建迭代任务' }}</span>
            <!-- W1：编辑模式固定头部直接显示任务名 + Persona，新建模式仍由正文里的目标 Persona 选择器决定 -->
            <span v-if="editingJobIdentity" class="persona-job-dialog__identity">
              <span class="persona-job-dialog__identity-task" :title="editingJobIdentity.taskName">{{ editingJobIdentity.taskName }}</span>
              <span class="persona-job-dialog__identity-sep" aria-hidden="true">·</span>
              <span class="persona-job-dialog__identity-persona" :title="`Persona ${editingJobIdentity.personaId}`">Persona {{ editingJobIdentity.personaId }}</span>
            </span>
          </div>
          <v-btn
            icon="mdi-close"
            variant="text"
            size="small"
            color="on-surface-variant"
            class="persona-job-dialog__close"
            aria-label="关闭迭代任务对话框"
            :disabled="actionLoading"
            @click="closeJobDialog"
          />
        </v-card-title>

        <!-- 只有正文滚动；左右内边距 24px，底部留 24px -->
        <v-card-text class="persona-job-dialog__body">
          <!-- ① 基础设置 -->
          <section class="persona-form-group" aria-labelledby="persona-form-basic">
            <h3 id="persona-form-basic" class="iris-section-title persona-form-group__title">
              <v-icon icon="mdi-cog-outline" color="primary" size="20" aria-hidden="true" />
              基础设置
            </h3>
            <div class="persona-form-group__body">
              <v-select
                v-if="!editingJobId"
                ref="personaFieldRef"
                v-model="form.persona_id"
                :items="iterablePersonas"
                item-title="persona_id"
                item-value="persona_id"
                label="目标 Persona"
                variant="outlined"
                :hint="personasDegraded ? 'PersonaManager 暂不可用，请稍后刷新' : '一个 Persona 只能创建一个任务'"
                persistent-hint
                :error="visibleErrors.persona_id.length > 0"
                :error-messages="visibleErrors.persona_id"
                @update:model-value="clearServerError('persona_id')"
              >
                <template #message="{ message }">
                  <PersonaFieldMessage :message="message" :error="visibleErrors.persona_id.length > 0" />
                </template>
              </v-select>

              <v-text-field
                ref="nameFieldRef"
                v-model="form.name"
                label="任务名称"
                variant="outlined"
                hint="可选；留空时以 Persona ID 显示"
                persistent-hint
                :error="visibleErrors.name.length > 0"
                :error-messages="visibleErrors.name"
                @update:model-value="clearServerError('name')"
              >
                <template #message="{ message }">
                  <PersonaFieldMessage :message="message" :error="visibleErrors.name.length > 0" />
                </template>
              </v-text-field>

              <div class="persona-field-grid">
                <v-select
                  v-model="form.goal_preset_id"
                  :items="goals"
                  item-title="display_name"
                  item-value="preset_id"
                  label="迭代方向"
                  variant="outlined"
                />
                <v-select
                  v-model="form.approval_mode"
                  :items="approvalModes"
                  label="审批模式"
                  variant="outlined"
                />
              </div>

              <v-textarea
                v-if="form.goal_preset_id === 'custom'"
                ref="customGoalFieldRef"
                v-model="form.custom_goal"
                label="自定义迭代方向"
                variant="outlined"
                rows="3"
                :counter="CUSTOM_GOAL_MAX_LEN"
                :error="visibleErrors.custom_goal.length > 0"
                :error-messages="visibleErrors.custom_goal"
                @update:model-value="clearServerError('custom_goal')"
              >
                <template #message="{ message }">
                  <PersonaFieldMessage :message="message" :error="visibleErrors.custom_goal.length > 0" />
                </template>
              </v-textarea>

              <v-select
                v-model="form.edit_mode"
                :items="editModes"
                label="人格编辑范围"
                variant="outlined"
              />

              <!-- 风险告警：正文改写为不拆词的分行说明；确认项移出告警块 -->
              <v-alert
                v-if="form.edit_mode === 'full_prompt'"
                type="warning"
                variant="tonal"
                density="comfortable"
                class="persona-risk-alert"
              >
                <div class="persona-risk-alert__title">
                  <span class="persona-nowrap">完整人格模式</span>会改写整份
                  <span class="persona-nowrap">system prompt</span>
                </div>
                <ul class="persona-risk-alert__list">
                  <li>影响该 <span class="persona-nowrap">Persona</span> 的<span class="persona-nowrap">全部会话</span>，不只是<span class="persona-nowrap">受控区块</span>。</li>
                  <li>会强制启用<span class="persona-nowrap">独立复核</span>与<span class="persona-nowrap">改动率限制</span>。</li>
                  <li>「<span class="persona-nowrap">独立复核</span>」是系统另起一次隔离上下文的审查调用，<strong class="persona-nowrap">不是人工审批</strong>；可单独指定审查 Provider/模型。未单独指定时，填写了<span class="persona-nowrap">生成 Provider</span> 就沿用该生成 Provider，否则按模块审查配置或宿主默认生效（可能与生成是<span class="persona-nowrap">同一个 Provider/模型</span>）。</li>
                  <li><span class="persona-nowrap">自动发布（默认）</span>不会等待人工批准；只有<span class="persona-nowrap">「人工审批」</span>模式会停在候选等待批准。</li>
                </ul>
              </v-alert>

              <v-checkbox
                v-if="form.edit_mode === 'full_prompt'"
                ref="fullPromptConfirmRef"
                v-model="fullPromptConfirmed"
                color="primary"
                label="我了解完整人格改写风险"
                density="compact"
                hide-details="auto"
                class="persona-form-checkbox persona-confirm-checkbox"
                :error="visibleErrors.full_prompt.length > 0"
                :error-messages="visibleErrors.full_prompt"
              >
                <template #message="{ message }">
                  <PersonaFieldMessage :message="message" :error="visibleErrors.full_prompt.length > 0" />
                </template>
              </v-checkbox>
            </div>
          </section>

          <!-- ② 学习语料范围 -->
          <section class="persona-form-group" aria-labelledby="persona-form-scope">
            <h3 id="persona-form-scope" class="iris-section-title persona-form-group__title">
              <v-icon icon="mdi-account-group-outline" color="primary" size="20" aria-hidden="true" />
              学习语料范围
            </h3>
            <div class="persona-form-group__body">
              <!-- W3：来源范围显式化，不再因清空最后一个 chip 静默变成「全部」 -->
              <fieldset class="persona-scope-field">
                <legend class="persona-scope-field__legend">学习来源群</legend>
                <!-- R3：旧任务私聊键 + keep 时群范围锁定，绝不同时显示「全部群聊」选中造成误导 -->
                <div v-if="legacyKeepGroupLock" class="persona-scope-locked" role="status">
                  <v-icon icon="mdi-lock-outline" size="16" color="primary" class="persona-scope-locked__icon" aria-hidden="true" />
                  <div class="persona-scope-locked__body">
                    <div class="persona-scope-locked__title">
                      <span class="persona-nowrap">旧任务实际范围：</span><span class="persona-scope-locked__detail">{{ legacyLockedGroupDetail }}</span>
                    </div>
                    <div v-if="legacyLockedRealGroupIds.length" class="persona-scope-locked__groups">
                      <v-chip
                        v-for="groupId in legacyLockedRealGroupIds"
                        :key="groupId"
                        :closable="false"
                        size="small"
                        variant="tonal"
                        class="persona-scope-chip"
                        :title="groupId"
                      >
                        <span class="persona-scope-chip__name">{{ scopeChipName('group', groupId) }}</span>
                        <span class="persona-scope-chip__id iris-mono">{{ groupId }}</span>
                      </v-chip>
                    </div>
                    <div class="persona-scope-locked__hint">
                      保留旧私聊来源时群范围锁定为旧任务实际范围；把下方旧私聊来源改为「学习全部已采集私聊」或「不再学习私聊」后，才会恢复全部群聊 / 仅指定群的选择。
                    </div>
                  </div>
                </div>
                <template v-else>
                <v-radio-group
                  :model-value="groupScopeMode"
                  inline
                  hide-details
                  density="compact"
                  color="primary"
                  class="persona-scope-field__mode"
                  aria-label="学习来源群范围"
                  @update:model-value="setGroupScopeMode"
                >
                  <v-radio value="all" color="primary" label="全部群聊" />
                  <v-radio value="specified" color="primary" label="仅指定群" />
                </v-radio-group>
                <div v-if="groupScopeMode === 'all'" class="persona-scope-all-note" role="status">
                  <v-icon icon="mdi-check-circle-outline" size="16" color="primary" aria-hidden="true" />
                  <span>{{ groupAllScopeNote }}</span>
                </div>
                <v-combobox
                  v-else
                  ref="groupFieldRef"
                  v-model="form.source_group_ids"
                  :items="groupItems"
                  item-title="title"
                  item-value="value"
                  :filter-keys="['title', 'value']"
                  label="选择或输入群 ID"
                  hint="从列表选择或输入群 ID 后回车添加，可多选。"
                  multiple
                  chips
                  closable-chips
                  variant="outlined"
                  persistent-hint
                  :error="visibleErrors.source_group_ids.length > 0"
                  :error-messages="visibleErrors.source_group_ids"
                  @update:model-value="clearServerError('source_group_ids')"
                >
                  <template #chip="{ item }">
                    <v-chip :closable="false" size="small" variant="tonal" class="persona-scope-chip">
                      <span class="persona-scope-chip__name">{{ scopeChipName('group', item.value) }}</span>
                      <v-tooltip
                        location="top"
                        :max-width="360"
                        content-class="persona-scope-tooltip"
                        open-delay="250"
                      >
                        <template #activator="{ props: tooltipProps }">
                          <span v-bind="tooltipProps" class="persona-scope-chip__id iris-mono">{{ item.value }}</span>
                        </template>
                        <span>{{ item.value }}</span>
                      </v-tooltip>
                      <button
                        type="button"
                        class="persona-scope-chip__remove"
                        :aria-label="scopeRemoveLabel('group', item.value)"
                        @mousedown.stop
                        @keydown.stop
                        @click.stop.prevent="removeScopeId('source_group_ids', item.value)"
                      >
                        <v-icon icon="mdi-close" size="18" aria-hidden="true" />
                      </button>
                    </v-chip>
                  </template>
                  <template #item="{ props: optionProps, item }">
                    <v-list-item v-bind="optionProps" class="persona-scope-option">
                      <template #title>
                        <span class="persona-scope-option__name">{{ scopeChipName('group', item.value) }}</span>
                      </template>
                      <template #subtitle>
                        <span class="persona-scope-option__id iris-mono">{{ item.value }}</span>
                      </template>
                    </v-list-item>
                  </template>
                  <template #message="{ message }">
                    <PersonaFieldMessage :message="message" :error="visibleErrors.source_group_ids.length > 0" />
                  </template>
                </v-combobox>
                </template>
              </fieldset>

              <fieldset class="persona-scope-field">
                <legend class="persona-scope-field__legend">学习来源用户</legend>
                <v-radio-group
                  :model-value="userScopeMode"
                  inline
                  hide-details
                  density="compact"
                  color="primary"
                  class="persona-scope-field__mode"
                  aria-label="学习来源用户范围"
                  @update:model-value="setUserScopeMode"
                >
                  <v-radio value="all" color="primary" label="全部用户" />
                  <v-radio value="specified" color="primary" label="仅指定用户" />
                </v-radio-group>
                <div v-if="userScopeMode === 'all'" class="persona-scope-all-note" role="status">
                  <v-icon icon="mdi-check-circle-outline" size="16" color="primary" aria-hidden="true" />
                  <span>当前范围：<strong>全部用户</strong>（所选群范围内的全部真人用户）。</span>
                </div>
                <v-combobox
                  v-else
                  ref="userFieldRef"
                  v-model="form.source_user_ids"
                  :items="userItems"
                  item-title="title"
                  item-value="value"
                  :filter-keys="['title', 'value']"
                  label="选择或输入用户 ID"
                  hint="从列表选择或输入用户 ID 后回车添加，可多选。"
                  multiple
                  chips
                  closable-chips
                  variant="outlined"
                  persistent-hint
                  :error="visibleErrors.source_user_ids.length > 0"
                  :error-messages="visibleErrors.source_user_ids"
                  @update:model-value="clearServerError('source_user_ids')"
                >
                  <template #chip="{ item }">
                    <v-chip :closable="false" size="small" variant="tonal" class="persona-scope-chip">
                      <span class="persona-scope-chip__name">{{ scopeChipName('user', item.value) }}</span>
                      <v-tooltip
                        location="top"
                        :max-width="360"
                        content-class="persona-scope-tooltip"
                        open-delay="250"
                      >
                        <template #activator="{ props: tooltipProps }">
                          <span v-bind="tooltipProps" class="persona-scope-chip__id iris-mono">{{ item.value }}</span>
                        </template>
                        <span>{{ item.value }}</span>
                      </v-tooltip>
                      <button
                        type="button"
                        class="persona-scope-chip__remove"
                        :aria-label="scopeRemoveLabel('user', item.value)"
                        @mousedown.stop
                        @keydown.stop
                        @click.stop.prevent="removeScopeId('source_user_ids', item.value)"
                      >
                        <v-icon icon="mdi-close" size="18" aria-hidden="true" />
                      </button>
                    </v-chip>
                  </template>
                  <template #item="{ props: optionProps, item }">
                    <v-list-item v-bind="optionProps" class="persona-scope-option">
                      <template #title>
                        <span class="persona-scope-option__name">{{ scopeChipName('user', item.value) }}</span>
                      </template>
                      <template #subtitle>
                        <span class="persona-scope-option__id iris-mono">{{ item.value }}</span>
                      </template>
                    </v-list-item>
                  </template>
                  <template #message="{ message }">
                    <PersonaFieldMessage :message="message" :error="visibleErrors.source_user_ids.length > 0" />
                  </template>
                </v-combobox>
              </fieldset>

              <!-- W2：旧任务 private: 私聊键迁移——独立展示、显式三选一、默认保留原范围（不默认扩围） -->
              <div
                v-if="migratedPrivateKeys.length"
                class="persona-migration-panel"
                role="group"
                aria-labelledby="persona-migration-title"
              >
                <div class="persona-migration-panel__header">
                  <v-icon icon="mdi-information-outline" size="20" color="info" class="persona-migration-panel__icon" aria-hidden="true" />
                  <div class="persona-migration-panel__intro">
                    <div id="persona-migration-title" class="persona-migration-panel__title">
                      旧任务含 {{ migratedPrivateKeys.length }} 个私聊键，请选择处理方式
                    </div>
                    <p class="persona-migration-panel__desc">
                      这些键以 <code>private:</code> 开头，是私聊会话而不是群；已从群标签中移出并作为「旧私聊来源」单独保留，不会混回群范围。
                    </p>
                  </div>
                </div>
                <div class="persona-migration-keys">
                  <div class="persona-migration-keys__label">旧私聊来源（{{ migratedPrivateKeys.length }} 个）</div>
                  <ul class="persona-migration-keys__list" aria-label="旧私聊来源键">
                    <li v-for="key in migratedPrivateKeys" :key="key"><code>{{ key }}</code></li>
                  </ul>
                </div>
                <v-radio-group
                  v-model="legacyPrivateChoice"
                  color="primary"
                  density="compact"
                  hide-details
                  class="persona-migration-options"
                  aria-label="旧私聊来源处理方式"
                >
                  <v-radio value="keep" color="primary" class="persona-migration-option">
                    <template #label>
                      <span class="persona-migration-option__body">
                        <span class="persona-migration-option__title">保留原范围（默认）</span>
                        <span class="persona-migration-option__desc">{{ legacyKeepDescription }}</span>
                      </span>
                    </template>
                  </v-radio>
                  <v-radio value="all_private" color="primary" class="persona-migration-option">
                    <template #label>
                      <span class="persona-migration-option__body">
                        <span class="persona-migration-option__title">改为学习全部已采集私聊</span>
                        <span class="persona-migration-option__desc">
                          等价于开启「包含私聊语料」；保存后不再限定具体会话，这 {{ migratedPrivateKeys.length }} 个旧私聊键会从来源中移除。
                        </span>
                      </span>
                    </template>
                  </v-radio>
                  <v-radio value="drop" color="primary" class="persona-migration-option">
                    <template #label>
                      <span class="persona-migration-option__body">
                        <span class="persona-migration-option__title">不再学习私聊</span>
                        <span class="persona-migration-option__desc">
                          关闭「包含私聊语料」并移除这 {{ migratedPrivateKeys.length }} 个旧私聊键，只保留真实群范围。
                        </span>
                      </span>
                    </template>
                  </v-radio>
                </v-radio-group>
                <div class="persona-migration-effect" role="status" aria-live="polite">
                  <v-icon icon="mdi-information-outline" size="15" color="info" class="persona-migration-effect__icon" aria-hidden="true" />
                  <span><strong>保存后实际生效范围：</strong>{{ legacyMigrationEffect }}</span>
                </div>
              </div>

              <div class="persona-private-block">
                <v-checkbox
                  v-if="!migratedPrivateKeys.length"
                  v-model="form.include_private"
                  color="primary"
                  label="包含私聊语料"
                  density="compact"
                  hide-details
                  class="persona-form-checkbox persona-private-checkbox"
                />
                <!-- W5：显示 persona_evolution.collect_private 当前采集状态；未开启时说明勾选仍需先配置 -->
                <div class="persona-privacy-note">
                  <v-icon icon="mdi-lock-outline" size="15" class="persona-privacy-note__icon" aria-hidden="true" />
                  <span class="persona-privacy-note__content">
                    <span class="persona-privacy-status" :class="collectPrivateStatusClass">
                      <v-icon :icon="collectPrivateStatusIcon" size="13" aria-hidden="true" />
                      {{ collectPrivateStatusLabel }}
                    </span>
                    <template v-if="!collectPrivateKnown">
                      私聊属于个人数据。请先确认已在插件配置开启「采集私聊语料」；<span class="persona-nowrap">勾选后</span>纳入全部已采集私聊，不受「学习来源群」限制。
                    </template>
                    <template v-else-if="collectPrivateEnabled">
                      私聊属于个人数据。启用「包含私聊语料」后纳入全部已采集私聊，不受「学习来源群」限制。
                    </template>
                    <template v-else>
                      私聊属于个人数据。请先到插件配置开启「采集私聊语料」，否则即使<span class="persona-nowrap">勾选「包含私聊语料」</span>也不会采集；开启后纳入全部已采集私聊，不受「学习来源群」限制。
                    </template>
                  </span>
                </div>
              </div>
            </div>
          </section>

          <!-- ③ 触发与保护 -->
          <section class="persona-form-group" aria-labelledby="persona-form-trigger">
            <h3 id="persona-form-trigger" class="iris-section-title persona-form-group__title">
              <v-icon icon="mdi-shield-check" color="primary" size="20" aria-hidden="true" />
              触发与保护
            </h3>
            <div class="persona-form-group__body">
              <div class="persona-field-grid">
                <v-text-field
                  ref="triggerFieldRef"
                  v-model.number="form.trigger_sample_count"
                  type="number"
                  inputmode="numeric"
                  :min="TRIGGER_SAMPLE_COUNT_MIN"
                  :max="TRIGGER_SAMPLE_COUNT_MAX"
                  step="1"
                  label="自动触发新增有效消息数"
                  suffix="条"
                  variant="outlined"
                  hint="范围 1–100000 条；新语料达到该数量后才会自动触发迭代。"
                  persistent-hint
                  :error="visibleErrors.trigger_sample_count.length > 0"
                  :error-messages="visibleErrors.trigger_sample_count"
                  @update:model-value="clearServerError('trigger_sample_count')"
                >
                  <template #message="{ message }">
                    <PersonaFieldMessage :message="message" :error="visibleErrors.trigger_sample_count.length > 0" />
                  </template>
                </v-text-field>

                <v-text-field
                  ref="intervalFieldRef"
                  v-model.number="form.min_interval_hours"
                  type="number"
                  inputmode="numeric"
                  :min="MIN_INTERVAL_HOURS_MIN"
                  :max="MIN_INTERVAL_HOURS_MAX"
                  step="1"
                  label="两次成功迭代最短间隔"
                  suffix="小时"
                  variant="outlined"
                  hint="范围 1–720 小时；两次成功迭代之间至少间隔的时长。"
                  persistent-hint
                  :error="visibleErrors.min_interval_hours.length > 0"
                  :error-messages="visibleErrors.min_interval_hours"
                  @update:model-value="clearServerError('min_interval_hours')"
                >
                  <template #message="{ message }">
                    <PersonaFieldMessage :message="message" :error="visibleErrors.min_interval_hours.length > 0" />
                  </template>
                </v-text-field>
              </div>

              <v-combobox
                ref="fragmentsFieldRef"
                v-model="form.protected_fragments"
                label="保护片段"
                hint="可选；不希望被改写的原文片段，输入后回车添加。"
                multiple
                chips
                closable-chips
                variant="outlined"
                persistent-hint
                :error="visibleErrors.protected_fragments.length > 0"
                :error-messages="visibleErrors.protected_fragments"
                @update:model-value="clearServerError('protected_fragments')"
              >
                <template #message="{ message }">
                  <PersonaFieldMessage :message="message" :error="visibleErrors.protected_fragments.length > 0" />
                </template>
              </v-combobox>
            </div>
          </section>

          <!-- ④ 高级设置 -->
          <section class="persona-form-group" aria-labelledby="persona-form-advanced">
            <h3 id="persona-form-advanced" class="iris-section-title persona-form-group__title">
              <v-icon icon="mdi-tune" color="primary" size="20" aria-hidden="true" />
              高级设置
            </h3>
            <div class="persona-form-group__body">
              <v-expansion-panels
                v-model="advancedPanels"
                multiple
                elevation="0"
                class="persona-advanced-panels"
              >
                <v-expansion-panel value="providers" class="persona-advanced-panel">
                  <v-expansion-panel-title class="persona-advanced-panel__title">
                    <div class="persona-advanced-panel__title-content">
                      <div class="persona-advanced-panel__heading">
                        <v-icon icon="mdi-tune" size="20" color="primary" class="persona-advanced-panel__icon" aria-hidden="true" />
                        <span class="persona-advanced-panel__label">模型 Provider</span>
                        <v-chip
                          size="x-small"
                          variant="tonal"
                          :color="providerRouting.customized ? 'primary' : undefined"
                          class="persona-advanced-panel__status"
                        >
                          {{ providerRouting.badge }}
                        </v-chip>
                      </div>
                      <!-- W5：显示实际生效的默认 Provider，而不是笼统的「沿用模块配置」 -->
                      <div class="persona-advanced-panel__summary">
                        <span class="persona-advanced-panel__summary-part">{{ providerRouting.generation }}</span>
                        <span class="persona-advanced-panel__summary-sep" aria-hidden="true">·</span>
                        <span class="persona-advanced-panel__summary-part">{{ providerRouting.review }}</span>
                      </div>
                    </div>
                  </v-expansion-panel-title>
                  <v-expansion-panel-text>
                    <p class="persona-advanced-panel__hint">
                      {{ providerDefaultHint }}
                    </p>
                    <div class="persona-field-grid persona-advanced-panel__fields">
                      <v-text-field
                        ref="providerFieldRef"
                        v-model="form.provider_id"
                        label="生成 Provider ID"
                        placeholder="沿用默认"
                        variant="outlined"
                        :hint="providerFieldHint('生成')"
                        persistent-hint
                        :error="visibleErrors.provider_id.length > 0"
                        :error-messages="visibleErrors.provider_id"
                        @update:model-value="clearServerError('provider_id')"
                      >
                        <template #message="{ message }">
                          <PersonaFieldMessage :message="message" :error="visibleErrors.provider_id.length > 0" />
                        </template>
                      </v-text-field>
                      <v-text-field
                        ref="reviewerFieldRef"
                        v-model="form.reviewer_provider_id"
                        label="审查 Provider ID"
                        placeholder="沿用默认"
                        variant="outlined"
                        :hint="providerFieldHint('审查')"
                        persistent-hint
                        :error="visibleErrors.reviewer_provider_id.length > 0"
                        :error-messages="visibleErrors.reviewer_provider_id"
                        @update:model-value="clearServerError('reviewer_provider_id')"
                      >
                        <template #message="{ message }">
                          <PersonaFieldMessage :message="message" :error="visibleErrors.reviewer_provider_id.length > 0" />
                        </template>
                      </v-text-field>
                    </div>
                  </v-expansion-panel-text>
                </v-expansion-panel>
              </v-expansion-panels>
            </div>
          </section>
        </v-card-text>

        <!-- R5：保存类全局错误在对话框内就地展示（主题 errorContainer），不遮输入并可直接重试 -->
        <div v-if="dialogSubmitError" class="persona-dialog-submit-error" role="alert">
          <v-icon icon="mdi-alert-circle-outline" size="20" class="persona-dialog-submit-error__icon" aria-hidden="true" />
          <div class="persona-dialog-submit-error__body">
            <div class="persona-dialog-submit-error__title">保存失败</div>
            <div class="persona-dialog-submit-error__text">{{ dialogSubmitError }}</div>
          </div>
          <v-btn
            variant="text"
            size="small"
            prepend-icon="mdi-refresh"
            class="persona-dialog-submit-error__retry"
            :loading="actionLoading"
            :disabled="actionLoading"
            @click="saveJob"
          >
            重试
          </v-btn>
        </div>

        <!-- 固定操作栏：取消 / 保存始终可见 -->
        <v-card-actions class="persona-job-dialog__actions">
          <v-spacer />
          <v-btn variant="text" :disabled="actionLoading" @click="closeJobDialog">取消</v-btn>
          <v-btn
            color="primary"
            :loading="actionLoading"
            :disabled="actionLoading"
            @click="saveJob"
          >
            保存
          </v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-dialog v-model="cloneDialog" max-width="500">
      <v-card>
        <v-card-title>克隆 default Persona</v-card-title>
        <v-card-text>
          <v-alert type="info" variant="tonal" density="compact" class="mb-3">只创建具名 Persona，不自动改变任何会话绑定。</v-alert>
          <v-text-field v-model="clonePersonaId" label="新 Persona ID" variant="outlined" maxlength="64" />
        </v-card-text>
        <v-card-actions><v-spacer /><v-btn variant="text" @click="cloneDialog = false">取消</v-btn><v-btn color="primary" :disabled="!clonePersonaId.trim()" :loading="actionLoading" @click="clonePersona">克隆</v-btn></v-card-actions>
      </v-card>
    </v-dialog>

    <v-dialog v-model="confirmDialog" max-width="520">
      <v-card>
        <v-card-title class="d-flex align-center"><v-icon icon="mdi-alert" color="warning" class="mr-2" />确认操作</v-card-title>
        <v-card-text>{{ confirmMessage }}</v-card-text>
        <v-card-actions><v-spacer /><v-btn variant="text" @click="confirmDialog = false">取消</v-btn><v-btn color="warning" variant="tonal" :loading="actionLoading" @click="executeConfirmed">确认</v-btn></v-card-actions>
      </v-card>
    </v-dialog>

    <!-- R4：有未保存修改时，标题 X 与取消统一弹出「放弃修改？」确认 -->
    <v-dialog v-model="discardDialog" max-width="440" class="iris-dialog persona-discard-dialog">
      <v-card>
        <v-card-title class="d-flex align-center persona-discard-dialog__title">
          <v-icon icon="mdi-alert-circle-outline" color="warning" size="22" class="mr-2" aria-hidden="true" />
          放弃修改？
        </v-card-title>
        <v-card-text class="persona-discard-dialog__body">
          当前迭代任务对话框里有未保存的修改。放弃后这些修改将丢失，任务配置保持原样。
        </v-card-text>
        <v-card-actions class="persona-discard-dialog__actions">
          <v-spacer />
          <v-btn variant="text" @click="discardDialog = false">继续编辑</v-btn>
          <v-btn color="error" variant="tonal" @click="confirmDiscardChanges">放弃修改</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-dialog v-model="rejectDialog" max-width="520">
      <v-card>
        <v-card-title>拒绝候选 v{{ targetRevision?.version }}</v-card-title>
        <v-card-text><v-textarea v-model="rejectReason" label="拒绝理由（可选）" variant="outlined" counter="500" /></v-card-text>
        <v-card-actions><v-spacer /><v-btn variant="text" @click="rejectDialog = false">取消</v-btn><v-btn color="error" variant="tonal" :loading="actionLoading" @click="rejectRevision">拒绝</v-btn></v-card-actions>
      </v-card>
    </v-dialog>

    <!-- R5：全局瞬时反馈使用克制的 M3 容器色 + 图标，不再用亮粉实底 error toast；放底部避开标题栏 -->
    <v-snackbar
      v-model="snackbar"
      location="bottom"
      :timeout="snackbarTone === 'error' ? 6500 : 4000"
      :class="['iris-global-snackbar', `iris-global-snackbar--${snackbarTone}`]"
    >
      <div class="iris-global-snackbar__content">
        <v-icon :icon="snackbarIcon" size="20" class="iris-global-snackbar__icon" aria-hidden="true" />
        <span class="iris-global-snackbar__text">{{ snackbarText }}</span>
      </div>
    </v-snackbar>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import ComponentDisabled from '@/components/ComponentDisabled.vue'
import GraphemeDiff from '@/components/persona-evolution/GraphemeDiff.vue'
import PersonaFieldMessage from '@/components/persona-evolution/PersonaFieldMessage.vue'
import { useComponentState } from '@/composables/useComponentState'
import {
  adoptEvolutionConflict,
  approveEvolutionRevision,
  clearEvolutionSamples,
  cloneDefaultPersona,
  createEvolutionJob,
  getEvolutionGoals,
  getEvolutionJob,
  getEvolutionJobs,
  getEvolutionPersonas,
  getEvolutionProviderInfo,
  getEvolutionRevisions,
  getEvolutionSampleStats,
  pauseEvolutionJob,
  rejectEvolutionRevision,
  resumeEvolutionJob,
  rollbackEvolutionRevision,
  runEvolutionJob,
  updateEvolutionJob
} from '@/api'
import type {
  EvolutionJob,
  EvolutionJobInput,
  EvolutionPersona,
  EvolutionProviderInfo,
  EvolutionRevision,
  EvolutionRun,
  EvolutionSampleStats
} from '@/types'
import {
  CUSTOM_GOAL_MAX_LEN,
  LIVE_VALIDATED_FIELDS,
  MIN_INTERVAL_HOURS_MAX,
  MIN_INTERVAL_HOURS_MIN,
  NAME_MAX_LEN,
  PERSONA_FORM_FIELDS,
  PROVIDER_ID_MAX_LEN,
  TRIGGER_SAMPLE_COUNT_MAX,
  TRIGGER_SAMPLE_COUNT_MIN,
  isPrivateScopeKey,
  mapServerFieldError,
  migrateLegacyScope,
  resolveGenerationRouting,
  resolveLegacyScopePayload,
  resolveReviewRouting,
  resolveScopeIdsForSubmit,
  restoreScopeMode,
  splitScopeIds,
  summarizeProviderRouting,
  toUserFacingGlobalError,
  validateIntegerRange,
  validateProtectedFragments,
  validateScopeField
} from '@/utils/personaEvolutionForm'
import type {
  LegacyPrivateChoice,
  PersonaFormField,
  ProviderRoutingInfo,
  ScopeKind,
  ScopeMode
} from '@/utils/personaEvolutionForm'

const { status, error: componentError, errorType, refreshState } = useComponentState('persona_evolution')
const tab = ref('jobs')
const loading = ref(false)
const actionLoading = ref(false)
const showFailedRecords = ref(false)
const jobs = ref<EvolutionJob[]>([])
const personas = ref<EvolutionPersona[]>([])
const personasDegraded = ref(false)
const goals = ref<Array<{ preset_id: string; display_name: string; text: string }>>([])
const sampleStats = ref<EvolutionSampleStats | null>(null)
const selectedJobId = ref<number | null>(null)
const selectedJob = ref<EvolutionJob | null>(null)
const runs = ref<EvolutionRun[]>([])
const revisions = ref<EvolutionRevision[]>([])
const FAILED_REVISION_STATUSES = ['failed_validation', 'publish_failed']
const failedRunCount = computed(() => runs.value.filter(run => run.status === 'failed').length)
const failedRevisionCount = computed(() => revisions.value.filter(revision => FAILED_REVISION_STATUSES.includes(revision.status)).length)
const failedRecordCount = computed(() => failedRunCount.value + failedRevisionCount.value)
const visibleRuns = computed(() => showFailedRecords.value ? runs.value : runs.value.filter(run => run.status !== 'failed'))
const visibleRevisions = computed(() => showFailedRecords.value
  ? revisions.value
  : revisions.value.filter(revision => !FAILED_REVISION_STATUSES.includes(revision.status)))
const jobDialog = ref(false)
const editingJobId = ref<number | null>(null)
const fullPromptConfirmed = ref(false)
/** W2：旧任务里从 source_group_ids 分流出来的 private: 旧私聊来源（独立展示；仅在迁移选项 keep 时原样提交） */
const migratedPrivateKeys = ref<string[]>([])
/** 旧任务原本的 include_private 开关值（迁移不擅自修改，由显式选项决定） */
const legacyOriginalIncludePrivate = ref(false)
/** W2：旧私聊来源处理方式，默认 keep=保留原范围，不默认扩围 */
const legacyPrivateChoice = ref<LegacyPrivateChoice>('keep')
/** W3：群/用户来源范围显式模式：all=全部（提交 []），specified=仅指定（必须至少一个） */
const groupScopeMode = ref<ScopeMode>('all')
const userScopeMode = ref<ScopeMode>('all')
/** W5：只读运行时信息（默认对话 Provider / 私聊采集开关） */
const providerInfo = ref<EvolutionProviderInfo | null>(null)
/** provider-info 是否正在请求；与 providerInfo===null 一起区分「读取中」与「失败未知」 */
const providerInfoLoading = ref(false)
let providerInfoRequestSeq = 0
/** 高级设置里默认折叠的 Provider 面板 */
const advancedPanels = ref<string[]>([])
/** 是否已尝试提交：未提交前不展示「必填」类错误，避免空表单一打开就飘红 */
const submitted = ref(false)
/** 后端字段校验失败时回填到具体字段的错误（用户修改该字段后清除） */
const serverErrors = ref<Partial<Record<PersonaFormField, string[]>>>({})
// 字段级校验失败时用于 scrollIntoView + focus 的组件实例
const personaFieldRef = ref<any>(null)
const nameFieldRef = ref<any>(null)
const customGoalFieldRef = ref<any>(null)
const fullPromptConfirmRef = ref<any>(null)
const groupFieldRef = ref<any>(null)
const userFieldRef = ref<any>(null)
const triggerFieldRef = ref<any>(null)
const intervalFieldRef = ref<any>(null)
const fragmentsFieldRef = ref<any>(null)
const providerFieldRef = ref<any>(null)
const reviewerFieldRef = ref<any>(null)
const cloneDialog = ref(false)
const clonePersonaId = ref('')
const confirmDialog = ref(false)
const confirmMessage = ref('')
const confirmedAction = ref<null | (() => Promise<void>)>(null)
/** R4：未保存修改的放弃确认与打开时快照 */
const discardDialog = ref(false)
const initialFormSnapshot = ref('')
/** R5：保存失败时的对话框内全局错误区（非字段错误） */
const dialogSubmitError = ref<string | null>(null)
const rejectDialog = ref(false)
const rejectReason = ref('')
const targetRevision = ref<EvolutionRevision | null>(null)
const snackbar = ref(false)
const snackbarText = ref('')
const snackbarTone = ref<'success' | 'error'>('success')

const blankForm = (): EvolutionJobInput => ({
  persona_id: '', name: '', goal_preset_id: 'natural', custom_goal: '',
  source_group_ids: [], source_user_ids: [], include_private: false, edit_mode: 'managed_block', approval_mode: 'auto',
  trigger_sample_count: 100, min_interval_hours: 24, provider_id: '', reviewer_provider_id: '', protected_fragments: []
})
const form = reactive<EvolutionJobInput>(blankForm())

const approvalModes = [
  { title: '自动发布（默认）', value: 'auto' },
  { title: '人工审批', value: 'manual' }
]
const editModes = [
  { title: '仅 IRIS_EVOLUTION 受控区块（推荐）', value: 'managed_block' },
  { title: '完整人格', value: 'full_prompt' }
]

const activeJobs = computed(() => jobs.value.filter(job => job.status === 'active').length)
const pendingCandidates = computed(() => revisions.value.filter(rev => rev.status === 'candidate').length)
const iterablePersonas = computed(() => personas.value.filter(p => p.iterable && (!p.has_job || p.persona_id === form.persona_id)))

interface ScopeOption {
  title: string
  value: string
}

// 来源名称映射：语料统计已带 group_name / user_name，优先展示可读名称，缺失时回退「群 · ID」/「用户 · ID」。
const groupNameMap = computed(() => {
  const map = new Map<string, string>()
  for (const row of sampleStats.value?.by_group || []) {
    const id = typeof row.group_id === 'string' ? row.group_id : ''
    const name = typeof row.group_name === 'string' ? row.group_name.trim() : ''
    if (id && name && !isPrivateScopeKey(id)) map.set(id, name)
  }
  return map
})
const userNameMap = computed(() => {
  const map = new Map<string, string>()
  for (const row of sampleStats.value?.by_user || []) {
    const id = typeof row.user_id === 'string' ? row.user_id : ''
    const name = typeof row.user_name === 'string' ? row.user_name.trim() : ''
    if (id && name) map.set(id, name)
  }
  return map
})

// 「学习来源群」下拉只列真正的群：private:<umo> 是私聊会话键（不是群），
// 已由「包含私聊语料」开关统一纳入（后端 include_private 时
// OR group_id LIKE 'private:%'），列在这里既误导又必然触发校验失败。
const groupItems = computed<ScopeOption[]>(() => {
  const seen = new Set<string>()
  const items: ScopeOption[] = []
  for (const row of sampleStats.value?.by_group || []) {
    const id = typeof row.group_id === 'string' ? row.group_id : ''
    if (!id.trim() || isPrivateScopeKey(id) || seen.has(id)) continue
    seen.add(id)
    items.push({ title: groupNameMap.value.get(id) || `群 · ${id}`, value: id })
  }
  return items
})
const userItems = computed<ScopeOption[]>(() => {
  const seen = new Set<string>()
  const items: ScopeOption[] = []
  for (const row of sampleStats.value?.by_user || []) {
    const id = typeof row.user_id === 'string' ? row.user_id : ''
    if (!id.trim() || seen.has(id)) continue
    seen.add(id)
    items.push({ title: userNameMap.value.get(id) || `用户 · ${id}`, value: id })
  }
  return items
})

function scopeChipName(kind: ScopeKind, value: unknown): string {
  const id = value === null || value === undefined ? '' : String(value)
  if (kind === 'group') return groupNameMap.value.get(id) || `群 · ${id}`
  return userNameMap.value.get(id) || `用户 · ${id}`
}

function scopeRemoveLabel(kind: ScopeKind, value: unknown): string {
  const id = value === null || value === undefined ? '' : String(value)
  const label = kind === 'group' ? '学习来源群' : '学习来源用户'
  const name = kind === 'group' ? groupNameMap.value.get(id) : userNameMap.value.get(id)
  return name ? `移除${label}「${name}」（ID：${id}）` : `移除${label} ID：${id}`
}

/** 主页摘要 chip：只展示可读群名，不把旧任务里的 private: 原始键暴露出来。 */
function groupScopeSummary(ids: readonly string[] | null | undefined): string {
  const { groups, privateKeys } = splitScopeIds(ids)
  if (!groups.length) return privateKeys.length ? '仅私聊' : '不限'
  return groups.map(id => groupNameMap.value.get(id) || `群 · ${id}`).join('、')
}

/** 旧任务的私聊键即使 include_private=false 也实际纳入了私聊语料，摘要按真实生效范围展示。 */
function jobIncludesPrivate(job: EvolutionJob): boolean {
  return Boolean(job.include_private) || (job.source_group_ids || []).some(isPrivateScopeKey)
}

function removeScopeId(field: 'source_group_ids' | 'source_user_ids', value: unknown) {
  if (actionLoading.value) return
  const id = value === null || value === undefined ? '' : String(value)
  form[field] = form[field].filter(item => String(item) !== id)
  clearServerError(field)
}

/** W1：编辑模式固定头部的身份副行——任务名取 selectedJob.name 或回退 persona_id；Persona 取 persona_id */
const editingJobIdentity = computed<{ taskName: string; personaId: string } | null>(() => {
  if (!editingJobId.value) return null
  const job = selectedJob.value
  const personaId = job?.persona_id?.trim() || ''
  const taskName = job?.name?.trim() || personaId || '未命名任务'
  return { taskName, personaId: personaId || '—' }
})

// ----------------------------------------------------------------------
// W2：旧私聊来源迁移（显式三选一，默认 keep 保留原范围，不默认扩围）
// ----------------------------------------------------------------------
const legacyKeepDescription = computed(() => {
  const count = migratedPrivateKeys.value.length
  if (legacyOriginalIncludePrivate.value) {
    return '原任务已开启「包含私聊语料」，原本就会学习全部已采集私聊；保留旧私聊键与开关状态，范围不变。'
  }
  return `仅继续学习这 ${count} 个私聊会话，不扩展为全部私聊，也不丢弃它们；旧私聊键原样保留。`
})

/** 当前「仅指定群」模式下会提交的真实群数量（全部群聊模式隐藏的旧选择不计入）。 */
const selectedSpecifiedGroupCount = computed(() =>
  groupScopeMode.value === 'specified'
    ? resolveScopeIdsForSubmit('specified', form.source_group_ids).length
    : 0
)

/** R3：旧任务含 private: 键且用户选择 keep 时，群范围控件进入锁定态（不再显示会误导的「全部群聊」选中）。 */
const legacyKeepGroupLock = computed(() =>
  migratedPrivateKeys.value.length > 0 && legacyPrivateChoice.value === 'keep'
)
/** 锁定态下真实保留的群（旧任务原本若还有真实群，仍应如实展示，不会丢失）。 */
const legacyLockedRealGroupIds = computed(() => {
  if (!legacyKeepGroupLock.value || groupScopeMode.value !== 'specified') return []
  return resolveScopeIdsForSubmit('specified', form.source_group_ids)
})
/** 锁定态实际范围正文（前缀「旧任务实际范围：」在模板中单独 nowrap）：私聊-only 明确写「仅这些私聊会话，不包含群聊」。 */
const legacyLockedGroupDetail = computed(() => {
  if (!legacyKeepGroupLock.value) return ''
  const realCount = legacyLockedRealGroupIds.value.length
  if (realCount === 0) {
    return legacyOriginalIncludePrivate.value
      ? '全部已采集私聊（原任务已开启「包含私聊语料」），不包含群聊'
      : '仅这些私聊会话，不包含群聊'
  }
  return legacyOriginalIncludePrivate.value
    ? `全部已采集私聊 + ${realCount} 个已指定真实群`
    : `${migratedPrivateKeys.value.length} 个旧私聊会话 + ${realCount} 个已指定真实群`
})

/** 迁移说明的动态文案：根据当前迁移选项 + 当前群范围模式，说明保存后真实生效的范围。 */
const legacyMigrationEffect = computed(() => {
  const count = migratedPrivateKeys.value.length
  if (!count) return ''
  if (groupScopeMode.value === 'specified' && selectedSpecifiedGroupCount.value === 0) {
    return '群范围选择了「仅指定群」但还没有添加真实群，请先选择群或把群范围切换为「全部群聊」后再保存。'
  }
  const groupCount = selectedSpecifiedGroupCount.value
  const choice = legacyPrivateChoice.value
  if (choice === 'keep') {
    if (legacyOriginalIncludePrivate.value) {
      if (groupCount > 0) {
        return `继续学习全部已采集私聊，以及这 ${groupCount} 个已指定真实群；旧私聊键原样保留。`
      }
      return '继续学习全部已采集私聊；旧私聊键原样保留，不包含群聊。'
    }
    if (groupCount > 0) {
      return `继续学习这 ${count} 个旧私聊会话，以及这 ${groupCount} 个已指定真实群；其他群和其他私聊不会纳入。`
    }
    return `仅继续学习这 ${count} 个旧私聊会话；旧私聊键原样保留，不包含群聊。`
  }
  if (choice === 'all_private') {
    if (groupCount > 0) {
      return `改为学习全部已采集私聊，以及这 ${groupCount} 个已指定真实群；旧的 ${count} 个私聊键会从来源中移除，不再限定具体会话。`
    }
    return `改为学习全部群聊与全部已采集私聊；旧的 ${count} 个私聊键会从来源中移除，不再限定具体会话。`
  }
  // drop：不再学习私聊
  if (groupCount > 0) {
    return `不再学习任何私聊，旧的 ${count} 个私聊键会被移除；仅继续学习这 ${groupCount} 个已指定真实群。`
  }
  return `不再学习任何私聊，旧的 ${count} 个私聊键会被移除；群范围保持「全部群聊」。`
})

/** 群范围正常选「全部群聊」时的说明（keep 锁定态由锁定控件单独说明，不走到这里）。 */
const groupAllScopeNote = computed(() => '当前范围：全部群聊（不限制来源群）。')

watch(legacyPrivateChoice, choice => {
  if (!migratedPrivateKeys.value.length) return
  form.include_private = choice === 'all_private'
    ? true
    : choice === 'drop'
      ? false
      : legacyOriginalIncludePrivate.value
})

// W4：任何一次编辑范围切换都要求重新确认完整人格风险（切走再切回也重置）
watch(() => form.edit_mode, () => {
  fullPromptConfirmed.value = false
})

// ----------------------------------------------------------------------
// W3：来源范围显式模式
// ----------------------------------------------------------------------
function setGroupScopeMode(value: unknown) {
  const mode: ScopeMode = value === 'specified' ? 'specified' : 'all'
  if (groupScopeMode.value === mode) return
  groupScopeMode.value = mode
  clearServerError('source_group_ids')
}

function setUserScopeMode(value: unknown) {
  const mode: ScopeMode = value === 'specified' ? 'specified' : 'all'
  if (userScopeMode.value === mode) return
  userScopeMode.value = mode
  clearServerError('source_user_ids')
}

// ----------------------------------------------------------------------
// W5：实际默认 Provider + 私聊采集前置状态（来自只读接口 provider-info）
// ----------------------------------------------------------------------
const providerRoutingInfo = computed<ProviderRoutingInfo>(() => {
  const info = providerInfo.value
  if (!info) {
    // R2：区分请求中的「读取中」与接口失败/尚未取得的「状态未知」，不能误报 LLMManager 不可用
    return {
      loadState: providerInfoLoading.value ? 'loading' : 'unknown',
      available: false,
      defaultProviderId: null,
      moduleProviderId: null,
      moduleReviewProviderId: null
    }
  }
  return {
    loadState: 'ready',
    available: info.available,
    defaultProviderId: info.default_provider_id,
    moduleProviderId: info.module_provider_id,
    moduleReviewProviderId: info.module_review_provider_id
  }
})

const providerRouting = computed(() => summarizeProviderRouting(
  form.provider_id,
  form.reviewer_provider_id,
  providerRoutingInfo.value
))

function providerDisplayValue(value: string | null | undefined): string | null {
  return typeof value === 'string' && value.trim() ? value.trim() : null
}

const providerDefaultHint = computed(() => {
  const info = providerInfo.value
  if (!info) {
    return providerInfoLoading.value
      ? '正在读取宿主 LLMManager、模块 Provider 配置与默认对话 Provider…'
      : '未能读取 Provider 路由信息（状态未知）；留空阶段仍由模块配置与宿主默认决定实际使用的 Provider。'
  }
  const hostDefault = info.available
    ? (providerDisplayValue(info.default_provider_id) ?? '未配置')
    : 'LLMManager 不可用'
  const moduleGeneration = providerDisplayValue(info.module_provider_id) ?? '未单独指定'
  const moduleReview = providerDisplayValue(info.module_review_provider_id) ?? '未单独指定'
  const summary = `宿主默认：${hostDefault}；模块生成配置：${moduleGeneration}；模块审查配置：${moduleReview}。`
  const precedence = '生效顺序：生成＝任务生成值 → 模块生成配置 → 宿主默认；审查＝任务审查值 → 任务生成值 → 模块审查配置 → 宿主默认。'
  if (!info.available) {
    return `宿主 LLMManager 当前不可用，未能读取默认对话 Provider。${summary}${precedence}`
  }
  if (!providerDisplayValue(info.default_provider_id)) {
    return `LLMManager 已可用，但宿主没有可用的默认对话 Provider。${summary}${precedence}`
  }
  return `${summary}${precedence}`
})

function providerFieldHint(stage: '生成' | '审查'): string {
  // 字段留空时的实际回退：生成按模块配置→宿主默认；审查先沿用本次生成，再到模块审查配置→宿主默认
  const routing = stage === '生成'
    ? resolveGenerationRouting('', providerRoutingInfo.value)
    : resolveReviewRouting('', form.provider_id, providerRoutingInfo.value)
  const description = routing.label.replace(/^(生成|审查)：/, '')
  return `仅${stage}阶段使用；留空时${description}。`
}

const collectPrivateKnown = computed(() => providerInfo.value !== null)
const collectPrivateEnabled = computed(() => providerInfo.value?.collect_private === true)
const collectPrivateStatusLabel = computed(() => {
  if (!collectPrivateKnown.value) return '私聊采集：状态未知'
  return collectPrivateEnabled.value ? '私聊采集：已开启' : '私聊采集：未开启'
})
const collectPrivateStatusIcon = computed(() => {
  if (!collectPrivateKnown.value) return 'mdi-help-circle'
  return collectPrivateEnabled.value ? 'mdi-check-circle-outline' : 'mdi-alert-circle-outline'
})
const collectPrivateStatusClass = computed(() => {
  if (!collectPrivateKnown.value) return 'persona-privacy-status--unknown'
  return collectPrivateEnabled.value ? 'persona-privacy-status--on' : 'persona-privacy-status--off'
})

async function refreshProviderInfo() {
  const requestSeq = ++providerInfoRequestSeq
  providerInfoLoading.value = true
  try {
    const info = await getEvolutionProviderInfo()
    if (requestSeq !== providerInfoRequestSeq) return
    providerInfo.value = info
  } catch {
    if (requestSeq !== providerInfoRequestSeq) return
    // 只读提示接口失败不影响任务列表与表单；路由状态显示「状态未知」，不误报 LLMManager 不可用
    providerInfo.value = null
  } finally {
    if (requestSeq === providerInfoRequestSeq) providerInfoLoading.value = false
  }
}

/** 纯前端规则校验（全量，不受 submitted 影响；可见性由 visibleErrors 决定）。 */
const formErrors = computed<Record<PersonaFormField, string[]>>(() => {
  const trimmedName = (form.name ?? '').trim()
  const trimmedGoal = (form.custom_goal ?? '').trim()
  const result: Record<PersonaFormField, string[]> = {
    persona_id: [],
    name: [],
    custom_goal: [],
    full_prompt: [],
    source_group_ids: validateScopeField('group', form.source_group_ids, groupScopeMode.value),
    source_user_ids: validateScopeField('user', form.source_user_ids, userScopeMode.value),
    trigger_sample_count: [],
    min_interval_hours: [],
    protected_fragments: validateProtectedFragments(form.protected_fragments),
    provider_id: [],
    reviewer_provider_id: []
  }

  if (!editingJobId.value && !form.persona_id?.trim()) {
    result.persona_id.push('请选择要迭代的目标 Persona。')
  }
  if (trimmedName.length > NAME_MAX_LEN) {
    result.name.push(`任务名称过长：当前 ${trimmedName.length} 个字符，最多 ${NAME_MAX_LEN} 个字符，请缩短。`)
  }
  if (form.goal_preset_id === 'custom') {
    if (!trimmedGoal) {
      result.custom_goal.push('请填写自定义迭代方向，或改选预设的迭代方向。')
    } else if (trimmedGoal.length > CUSTOM_GOAL_MAX_LEN) {
      result.custom_goal.push(`自定义迭代方向过长：当前 ${trimmedGoal.length} 个字符，最多 ${CUSTOM_GOAL_MAX_LEN} 个字符，请精简。`)
    }
  }
  if (form.edit_mode === 'full_prompt' && !fullPromptConfirmed.value) {
    result.full_prompt.push('请先勾选「我了解完整人格改写风险」，再保存完整人格模式的任务。')
  }

  const triggerMessage = validateIntegerRange(form.trigger_sample_count, {
    label: '自动触发新增有效消息数',
    min: TRIGGER_SAMPLE_COUNT_MIN,
    max: TRIGGER_SAMPLE_COUNT_MAX,
    unit: '条'
  })
  if (triggerMessage) result.trigger_sample_count.push(triggerMessage)

  const intervalMessage = validateIntegerRange(form.min_interval_hours, {
    label: '两次成功迭代最短间隔',
    min: MIN_INTERVAL_HOURS_MIN,
    max: MIN_INTERVAL_HOURS_MAX,
    unit: '小时'
  })
  if (intervalMessage) result.min_interval_hours.push(intervalMessage)

  const providerId = (form.provider_id ?? '').trim()
  if (providerId.length > PROVIDER_ID_MAX_LEN) {
    result.provider_id.push(`生成 Provider ID 过长：当前 ${providerId.length} 个字符，最多 ${PROVIDER_ID_MAX_LEN} 个字符，请缩短。`)
  }
  const reviewerId = (form.reviewer_provider_id ?? '').trim()
  if (reviewerId.length > PROVIDER_ID_MAX_LEN) {
    result.reviewer_provider_id.push(`审查 Provider ID 过长：当前 ${reviewerId.length} 个字符，最多 ${PROVIDER_ID_MAX_LEN} 个字符，请缩短。`)
  }
  return result
})

/** 当前应展示在字段下方的错误：实时字段始终展示，其余字段等首次提交后展示；并合并服务端回填的错误。 */
const visibleErrors = computed<Record<PersonaFormField, string[]>>(() => {
  const visible = {} as Record<PersonaFormField, string[]>
  for (const field of PERSONA_FORM_FIELDS) {
    const base = submitted.value || LIVE_VALIDATED_FIELDS.has(field) ? formErrors.value[field] : []
    const server = serverErrors.value[field] ?? []
    visible[field] = server.length ? [...server, ...base.filter(message => !server.includes(message))] : base
  }
  return visible
})

function clearServerError(field: PersonaFormField) {
  if (!serverErrors.value[field]?.length) return
  const next = { ...serverErrors.value }
  delete next[field]
  serverErrors.value = next
}

function resetFormFeedback() {
  submitted.value = false
  serverErrors.value = {}
  advancedPanels.value = []
}

const fieldControls: Record<PersonaFormField, { value: any }> = {
  persona_id: personaFieldRef,
  name: nameFieldRef,
  custom_goal: customGoalFieldRef,
  full_prompt: fullPromptConfirmRef,
  source_group_ids: groupFieldRef,
  source_user_ids: userFieldRef,
  trigger_sample_count: triggerFieldRef,
  min_interval_hours: intervalFieldRef,
  protected_fragments: fragmentsFieldRef,
  provider_id: providerFieldRef,
  reviewer_provider_id: reviewerFieldRef
}

/** 校验失败时：需要的话先展开高级设置，再把字段滚到滚动区中间并聚焦。 */
async function focusValidationError(field: PersonaFormField) {
  if ((field === 'provider_id' || field === 'reviewer_provider_id') && !advancedPanels.value.includes('providers')) {
    advancedPanels.value = [...advancedPanels.value, 'providers']
    await nextTick()
    // 等展开过渡完成后再聚焦/滚动，避免目标在动画中位移
    await new Promise<void>(resolve => window.setTimeout(resolve, 220))
  }
  const control = fieldControls[field].value
  const root = control?.$el as HTMLElement | undefined
  if (typeof control?.focus === 'function') {
    control.focus()
  } else {
    root?.querySelector<HTMLElement>('input, textarea, button')?.focus()
  }
  if (root && typeof root.scrollIntoView === 'function') {
    const reduceMotion = typeof window.matchMedia === 'function'
      && window.matchMedia('(prefers-reduced-motion: reduce)').matches
    root.scrollIntoView({ block: 'center', inline: 'nearest', behavior: reduceMotion ? 'auto' : 'smooth' })
  }
}

function closeJobDialog() {
  if (actionLoading.value) return
  // R4：X / 取消统一出口——有未保存改动先确认，没改动直接关闭
  if (isJobDialogDirty.value) {
    discardDialog.value = true
    return
  }
  initialFormSnapshot.value = ''
  jobDialog.value = false
}

function confirmDiscardChanges() {
  discardDialog.value = false
  initialFormSnapshot.value = ''
  dialogSubmitError.value = null
  jobDialog.value = false
}

const snackbarIcon = computed(() => (snackbarTone.value === 'error' ? 'mdi-alert-circle-outline' : 'mdi-check-circle-outline'))

function notify(message: string, tone: 'success' | 'error' = 'success') {
  snackbarTone.value = tone
  // R5：错误类全局提示先脱敏，原始字段名/技术异常不直接展示；成功提示原样展示
  snackbarText.value = tone === 'error' ? toUserFacingGlobalError(message) : message
  snackbar.value = true
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}

async function loadAll() {
  loading.value = true
  try {
    const [jobList, personaResult, goalList, stats] = await Promise.all([
      getEvolutionJobs(),
      getEvolutionPersonas(),
      getEvolutionGoals(),
      getEvolutionSampleStats(),
      refreshProviderInfo()
    ])
    jobs.value = jobList
    personas.value = personaResult.personas
    personasDegraded.value = personaResult.degraded
    goals.value = goalList
    sampleStats.value = stats
    if (selectedJobId.value && jobList.some(job => job.id === selectedJobId.value)) {
      await selectJob(selectedJobId.value)
    } else if (jobList.length) {
      await selectJob(jobList[0].id)
    } else {
      selectedJobId.value = null
      selectedJob.value = null
      runs.value = []
      revisions.value = []
    }
  } catch (error) {
    notify(errorMessage(error), 'error')
  } finally {
    loading.value = false
  }
}

async function selectJob(jobId: number) {
  selectedJobId.value = jobId
  try {
    const [detail, timeline] = await Promise.all([getEvolutionJob(jobId), getEvolutionRevisions(jobId)])
    selectedJob.value = detail.job
    runs.value = detail.runs
    revisions.value = timeline
    const index = jobs.value.findIndex(job => job.id === jobId)
    if (index >= 0) jobs.value[index] = detail.job
  } catch (error) {
    notify(errorMessage(error), 'error')
  }
}

function setForm(source: EvolutionJobInput) {
  Object.assign(form, blankForm(), source)
}

function openCreate() {
  editingJobId.value = null
  fullPromptConfirmed.value = false
  migratedPrivateKeys.value = []
  legacyOriginalIncludePrivate.value = false
  legacyPrivateChoice.value = 'keep'
  groupScopeMode.value = 'all'
  userScopeMode.value = 'all'
  dialogSubmitError.value = null
  discardDialog.value = false
  resetFormFeedback()
  setForm(blankForm())
  jobDialog.value = true
  captureInitialSnapshot()
  void refreshProviderInfo()
}

function openEdit() {
  const job = selectedJob.value
  if (!job) return
  editingJobId.value = job.id
  // W4：已有 full_prompt 任务也必须在本次编辑中重新确认风险，不预勾选
  fullPromptConfirmed.value = false
  dialogSubmitError.value = null
  discardDialog.value = false
  resetFormFeedback()
  // W2：旧任务可能把 private:<umo> 私聊键误存在 source_group_ids 里。
  // 打开编辑时把它们分流到独立的「旧私聊来源」，群字段只保留真实群；
  // 不再自动开启 include_private（不默认扩围），由迁移选项显式决定（默认 keep 保留原范围）。
  const migration = migrateLegacyScope(job.source_group_ids, job.include_private)
  migratedPrivateKeys.value = migration.privateKeys
  legacyOriginalIncludePrivate.value = migration.includePrivate
  legacyPrivateChoice.value = 'keep'
  // W3：按已保存的真实 ID 是否非空还原范围模式；判定群模式时忽略旧 private: 键
  groupScopeMode.value = restoreScopeMode(job.source_group_ids, { ignorePrivateKeys: true })
  userScopeMode.value = restoreScopeMode(job.source_user_ids)
  setForm({
    name: job.name,
    goal_preset_id: job.goal_preset_id,
    custom_goal: job.custom_goal,
    source_group_ids: migration.groups,
    source_user_ids: [...job.source_user_ids],
    include_private: migration.includePrivate,
    edit_mode: job.edit_mode,
    approval_mode: job.approval_mode,
    trigger_sample_count: job.trigger_sample_count,
    min_interval_hours: job.min_interval_hours,
    provider_id: job.provider_id,
    reviewer_provider_id: job.reviewer_provider_id,
    protected_fragments: [...job.protected_fragments]
  })
  jobDialog.value = true
  captureInitialSnapshot()
  void refreshProviderInfo()
}

function normalizedForm(): EvolutionJobInput {
  const normalize = (items: unknown[]) => [...new Set(items.map(item => String(item).trim()).filter(Boolean))]
  // W3：全部 → []（不限制）；仅指定 → 选中/输入的真实 ID。隐藏的旧选择不计入。
  const groupIdsFromMode = resolveScopeIdsForSubmit(groupScopeMode.value, form.source_group_ids)
  const userIdsFromMode = resolveScopeIdsForSubmit(userScopeMode.value, form.source_user_ids)
  let sourceGroupIds = groupIdsFromMode
  let includePrivate = form.include_private
  if (migratedPrivateKeys.value.length) {
    // W2：① keep 原样带回旧私聊键并保持旧 include_private；② all_private 开启并移除旧键；③ drop 关闭并移除旧键
    const migrated = resolveLegacyScopePayload(
      legacyPrivateChoice.value,
      legacyOriginalIncludePrivate.value,
      groupIdsFromMode,
      migratedPrivateKeys.value
    )
    sourceGroupIds = migrated.source_group_ids
    includePrivate = migrated.include_private
  }
  return {
    ...form,
    persona_id: form.persona_id?.trim(),
    name: form.name.trim(),
    custom_goal: form.custom_goal.trim(),
    source_group_ids: sourceGroupIds,
    source_user_ids: userIdsFromMode,
    include_private: includePrivate,
    trigger_sample_count: Number(form.trigger_sample_count),
    min_interval_hours: Number(form.min_interval_hours),
    provider_id: form.provider_id.trim(),
    reviewer_provider_id: form.reviewer_provider_id.trim(),
    protected_fragments: normalize(form.protected_fragments)
  }
}

/** R4：打开时快照含提交载荷 + 范围模式/迁移选择/风险确认，任一项变化即 dirty。 */
function formStateSnapshot(): string {
  return JSON.stringify({
    payload: normalizedForm(),
    groupScopeMode: groupScopeMode.value,
    userScopeMode: userScopeMode.value,
    legacyPrivateChoice: legacyPrivateChoice.value,
    fullPromptConfirmed: fullPromptConfirmed.value
  })
}

const isJobDialogDirty = computed(() => jobDialog.value && initialFormSnapshot.value !== formStateSnapshot())

function captureInitialSnapshot() {
  initialFormSnapshot.value = formStateSnapshot()
}

async function saveJob() {
  if (actionLoading.value) return
  dialogSubmitError.value = null
  submitted.value = true
  serverErrors.value = {}
  // 表单校验失败只走字段级错误，不弹顶部 snackbar
  const firstInvalid = PERSONA_FORM_FIELDS.find(field => formErrors.value[field].length > 0)
  if (firstInvalid) {
    await focusValidationError(firstInvalid)
    return
  }
  actionLoading.value = true
  try {
    const payload = normalizedForm()
    if (editingJobId.value) {
      const { persona_id: _personaId, ...editable } = payload
      await updateEvolutionJob(editingJobId.value, editable)
      notify('迭代任务已更新')
    } else {
      await createEvolutionJob(payload)
      notify('迭代任务已创建；历史语料不会立刻触发自动发布')
    }
    // 保存成功：重置打开快照，关闭对话框不再触发放弃确认
    initialFormSnapshot.value = ''
    jobDialog.value = false
    await loadAll()
  } catch (error) {
    const rawMessage = errorMessage(error)
    const mapped = mapServerFieldError(rawMessage)
    if (mapped) {
      // 服务端字段校验失败：同样落到字段下方并滚动聚焦，而不是用 snackbar 盖住表单
      serverErrors.value = { ...serverErrors.value, [mapped.field]: [mapped.message] }
      await nextTick()
      await focusValidationError(mapped.field)
    } else {
      // R5：非字段错误进入对话框内主题错误区（不遮输入、可重试）；原始字段名/技术异常不直接展示
      dialogSubmitError.value = toUserFacingGlobalError(rawMessage, '保存失败，请稍后重试。')
    }
  } finally {
    actionLoading.value = false
  }
}

async function clonePersona() {
  actionLoading.value = true
  try {
    const message = await cloneDefaultPersona(clonePersonaId.value.trim())
    notify(message)
    cloneDialog.value = false
    clonePersonaId.value = ''
    const result = await getEvolutionPersonas()
    personas.value = result.personas
    personasDegraded.value = result.degraded
  } catch (error) {
    notify(errorMessage(error), 'error')
  } finally {
    actionLoading.value = false
  }
}

function askConfirmation(message: string, action: () => Promise<void>) {
  confirmMessage.value = message
  confirmedAction.value = action
  confirmDialog.value = true
}

async function executeConfirmed() {
  if (!confirmedAction.value) return
  actionLoading.value = true
  try {
    await confirmedAction.value()
    confirmDialog.value = false
    await loadAll()
  } catch (error) {
    notify(errorMessage(error), 'error')
  } finally {
    actionLoading.value = false
    confirmedAction.value = null
  }
}

function confirmJobAction(action: 'pause' | 'resume' | 'run' | 'adopt') {
  if (!selectedJob.value) return
  const id = selectedJob.value.id
  const actions = {
    pause: { message: '暂停后不会自动迭代，但历史与语料仍会保留。', run: () => pauseEvolutionJob(id) },
    resume: { message: '恢复任务并清除错误熔断计数？', run: () => resumeEvolutionJob(id) },
    run: { message: '立即执行会绕过 100 条与 24 小时自动门槛，但仍要求至少 20 条有效语料并经过全部安全校验。', run: () => runEvolutionJob(id) },
    adopt: { message: '将 AstrBot 当前 Persona 作为新的可信基线，解除冲突；不会回放冲突前候选。', run: () => adoptEvolutionConflict(id) }
  }
  const selected = actions[action]
  askConfirmation(selected.message, async () => {
    const result = await selected.run()
    notify(String(result.message || '操作成功'))
  })
}

function confirmRevisionAction(action: 'approve' | 'rollback', revision: EvolutionRevision) {
  targetRevision.value = revision
  const message = action === 'approve'
    ? `批准 v${revision.version} 后将立即写入 Persona；服务端会重新校验基线哈希和全部发布闸门。`
    : `回滚到 v${revision.version} 会创建一个新的 Revision，不会删除后续历史。`
  askConfirmation(message, async () => {
    if (action === 'approve') await approveEvolutionRevision(revision.id)
    else await rollbackEvolutionRevision(revision.id)
    notify(action === 'approve' ? '候选已批准并发布' : '已创建并应用回滚版本')
  })
}

function openReject(revision: EvolutionRevision) {
  targetRevision.value = revision
  rejectReason.value = ''
  rejectDialog.value = true
}

async function rejectRevision() {
  if (!targetRevision.value) return
  actionLoading.value = true
  try {
    await rejectEvolutionRevision(targetRevision.value.id, rejectReason.value.trim())
    rejectDialog.value = false
    notify('候选已拒绝')
    await loadAll()
  } catch (error) {
    notify(errorMessage(error), 'error')
  } finally {
    actionLoading.value = false
  }
}

function confirmClearSamples(scope: { group_id?: string; user_id?: string }) {
  const label = scope.group_id ? `群 ${scope.group_id}` : scope.user_id ? `用户 ${scope.user_id}` : '全部'
  askConfirmation(`确认清除${label}的学习语料？此操作不影响 Revision 历史，但语料原文不可恢复。`, async () => {
    const count = await clearEvolutionSamples(scope)
    notify(`已清除 ${count} 条语料`)
  })
}

const jobStatusLabel = (value: string) => ({ active: '运行中', paused: '已暂停', conflict: '冲突', paused_error: '错误暂停' }[value] || value)
const jobStatusColor = (value: string) => ({ active: 'success', paused: 'default', conflict: 'warning', paused_error: 'error' }[value] || 'default')
const revisionStatusLabel = (value: string) => ({ candidate: '待审批', publishing: '发布中', applied: '已应用', rejected: '已拒绝', failed_validation: '校验失败', publish_failed: '发布失败', external_change: '外部修改', rollback: '回滚', no_change: '无变化' }[value] || value)
const revisionStatusColor = (value: string) => ({ candidate: 'warning', publishing: 'info', applied: 'success', rejected: 'default', failed_validation: 'error', publish_failed: 'error', external_change: 'warning', rollback: 'info', no_change: 'default' }[value] || 'default')
const editModeLabel = (value: string) => value === 'managed_block' ? '受控区块' : '完整人格'
const goalName = (id: string) => goals.value.find(goal => goal.preset_id === id)?.display_name || id
const scopeLabel = (items: string[]) => items.length ? items.join(', ') : '不限'
const canRollback = (revision: EvolutionRevision) => ['applied', 'rollback'].includes(revision.status)
const formatTime = (value: number | null | undefined) => value ? new Date(value * 1000).toLocaleString('zh-CN', { hour12: false }) : '—'

const handleGlobalRefresh = () => loadAll()
onMounted(() => {
  loadAll()
  window.addEventListener('iris:refresh', handleGlobalRefresh)
})
onUnmounted(() => window.removeEventListener('iris:refresh', handleGlobalRefresh))
</script>

<style scoped>
.persona-hero {
  overflow: hidden;
}
.persona-hero__layout {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
}
.persona-hero__heading {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  min-width: 0;
}
.persona-hero__icon {
  display: grid;
  flex: 0 0 auto;
  width: 48px;
  height: 48px;
  place-items: center;
  border-radius: 14px;
  background: rgba(var(--v-theme-primary), 0.12);
}
.persona-hero__title {
  margin: 0 0 5px;
  color: rgba(var(--v-theme-on-surface), 0.92);
  font-size: 1.35rem;
  font-weight: 700;
  line-height: 1.3;
}
.persona-hero__subtitle {
  max-width: 620px;
  margin: 0;
  color: rgba(var(--v-theme-on-surface), 0.62);
  font-size: 0.9rem;
  line-height: 1.6;
}
.persona-hero__actions {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 10px;
}
.persona-create-btn {
  box-shadow: 0 6px 16px rgba(var(--v-theme-primary), 0.24) !important;
}
.persona-safety-note {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  padding: 10px 12px;
  color: rgba(var(--v-theme-on-surface), 0.68);
  background: rgba(var(--v-theme-primary), 0.055);
  border: 1px solid rgba(var(--v-theme-primary), 0.1);
  border-radius: 9px;
  font-size: 0.8rem;
  line-height: 1.55;
}
.persona-safety-note .v-icon {
  flex: 0 0 auto;
  margin-top: 1px;
}
.persona-onboarding-card {
  overflow: hidden;
}
.persona-onboarding-steps {
  display: grid;
  gap: 18px;
}
.persona-onboarding-step {
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr);
  align-items: start;
  gap: 12px;
}
.persona-onboarding-step__index {
  display: grid;
  width: 30px;
  height: 30px;
  place-items: center;
  color: rgb(var(--v-theme-primary));
  background: rgba(var(--v-theme-primary), 0.12);
  border-radius: 50%;
  font-size: 0.78rem;
  font-weight: 700;
}
.persona-onboarding-cta {
  display: flex;
  flex-direction: column;
  justify-content: center;
  background: linear-gradient(
    145deg,
    rgba(var(--v-theme-primary), 0.12),
    rgba(var(--v-theme-primary), 0.035)
  );
  border-left: 1px solid rgba(var(--v-theme-primary), 0.1);
}
.persona-onboarding-cta__icon {
  display: grid;
  width: 52px;
  height: 52px;
  place-items: center;
  color: rgb(var(--v-theme-on-primary));
  background: rgb(var(--v-theme-primary));
  border-radius: 15px;
  box-shadow: 0 6px 16px rgba(var(--v-theme-primary), 0.22);
}
.job-list-title :deep(.v-btn .v-icon) {
  margin-right: 4px;
}
.job-list-card { min-height: 320px; }
.job-list-card :deep(.v-list-item) { margin-bottom: 6px; border: 1px solid rgba(var(--v-theme-on-surface), 0.06); }
.job-list-card :deep(.v-list-item--active) { border-color: rgba(var(--v-theme-primary), 0.3); }
.revision-summary { flex: 1 1 240px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.revision-panels :deep(.v-expansion-panel) { border: 1px solid rgba(var(--v-theme-on-surface), 0.08); margin-bottom: 6px; }
.run-result { max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
code { color: rgb(var(--v-theme-primary)); }

/* ============ 迭代任务对话框（复用 .iris-dialog：标题固定、带分隔线） ============ */
.persona-job-dialog__card {
  display: flex;
  flex-direction: column;
  max-height: calc(100dvh - 48px);
}
.persona-job-dialog__title {
  display: flex;
  align-items: center;
  flex-wrap: nowrap !important;
  gap: 10px;
  min-height: 64px;
  margin: 0;
  padding: 16px 16px 12px 24px;
  color: rgba(var(--v-theme-on-surface), 0.94);
  font-size: 1.125rem;
  font-weight: 600;
  line-height: 1.4;
  letter-spacing: 0.01em;
}
.persona-job-dialog__title-icon {
  flex: 0 0 auto;
}
.persona-job-dialog__title-block {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}
.persona-job-dialog__title-text {
  display: block;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
/* W1：编辑模式的身份副行（任务名 · Persona persona_id），固定在标题栏内 */
.persona-job-dialog__identity {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0 6px;
  min-width: 0;
  color: rgb(var(--v-theme-onSurfaceVariant, 198, 197, 208));
  font-size: 0.8125rem;
  font-weight: 500;
  line-height: 1.45;
  letter-spacing: 0.01em;
}
.persona-job-dialog__identity-task,
.persona-job-dialog__identity-persona {
  min-width: 0;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.persona-job-dialog__identity-sep {
  flex: 0 0 auto;
  opacity: 0.6;
}
.persona-job-dialog__title .persona-job-dialog__close.v-btn {
  flex: 0 0 auto;
  width: 40px;
  height: 40px;
  min-width: 40px;
  margin-right: -4px;
  /* 项目主题在 main.ts 以 camelCase 注册 onSurfaceVariant；生成的主题样式表里 kebab 变量会被默认值覆盖，
     因此这里优先取项目实际提供的 on-surface-variant 色值（v-btn 的 color prop 自带 !important，需同级覆盖）。 */
  color: rgb(var(--v-theme-onSurfaceVariant, 198, 197, 208)) !important;
}
.persona-job-dialog__title .persona-job-dialog__close.v-btn:hover:not(:disabled) {
  color: rgb(var(--v-theme-onSurface, 228, 227, 235)) !important;
}
/* 唯一滚动容器：左右内边距 24px 一致，底部 24px，顶部 20px */
.persona-job-dialog__body {
  flex: 1 1 auto;
  min-height: 0;
  padding: 20px 24px 24px !important;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
}
.persona-job-dialog__actions {
  flex: 0 0 auto;
  gap: 8px;
  padding: 12px 24px;
  border-top: 1px solid var(--iris-border-color);
  background: rgb(var(--v-theme-surface));
}
/* R5：保存失败时的对话框内主题错误区（errorContainer / onErrorContainer） */
.persona-dialog-submit-error {
  display: flex;
  flex: 0 0 auto;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 24px;
  color: rgb(var(--v-theme-onErrorContainer, 255, 218, 214));
  background: rgb(var(--v-theme-errorContainer, 147, 0, 10));
  border-top: 1px solid rgba(var(--v-theme-onErrorContainer, 255, 218, 214), 0.18);
}
.persona-dialog-submit-error__icon {
  flex: 0 0 auto;
  margin-top: 1px;
  color: inherit !important;
  opacity: 1 !important;
}
.persona-dialog-submit-error__body {
  flex: 1 1 auto;
  min-width: 0;
}
.persona-dialog-submit-error__title {
  font-size: 0.8125rem;
  font-weight: 600;
  line-height: 1.5;
  letter-spacing: 0.01em;
}
.persona-dialog-submit-error__text {
  margin-top: 1px;
  font-size: 0.8125rem;
  line-height: 1.55;
  overflow-wrap: anywhere;
  text-wrap: pretty;
  opacity: 0.96;
}
.persona-dialog-submit-error__retry.v-btn {
  flex: 0 0 auto;
  color: inherit !important;
  letter-spacing: 0.02em;
}
.persona-dialog-submit-error__retry.v-btn :deep(.v-icon) {
  color: inherit !important;
  opacity: 1 !important;
}
.persona-dialog-submit-error__retry.v-btn:hover:not(:disabled) {
  background: rgba(var(--v-theme-onErrorContainer, 255, 218, 214), 0.12);
}

/* R4：放弃修改确认（复用 iris-dialog） */
.persona-discard-dialog .v-card {
  background: rgb(var(--v-theme-surfaceContainerHigh, 38, 38, 45)) !important;
  border: 1px solid var(--iris-border-color-strong);
  box-shadow: var(--iris-shadow-lg);
}
.persona-discard-dialog__title {
  display: flex;
  align-items: center;
  color: rgba(var(--v-theme-on-surface), 0.94);
  font-size: 1.0625rem;
  font-weight: 600;
  letter-spacing: 0.01em;
}
.persona-discard-dialog__body {
  color: rgba(var(--v-theme-on-surface), 0.8);
  font-size: 0.875rem;
  line-height: 1.65;
}
.persona-discard-dialog__actions {
  gap: 8px;
  padding: 8px 24px 16px;
}

/* ============ 表单分组：4 组、24px 组间距、复用 iris-section-title ============ */
.persona-form-group + .persona-form-group {
  margin-top: 24px;
}
.persona-form-group__title {
  margin: 0 0 12px;
  color: rgba(var(--v-theme-on-surface), 0.9);
  font-size: 0.9375rem;
  font-weight: 600;
  line-height: 1.4;
  letter-spacing: 0.02em;
}
.persona-form-group__title :deep(.v-icon) {
  flex: 0 0 auto;
  margin-right: 8px;
  opacity: 0.95;
}
.persona-form-group__body {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}
.persona-field-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-items: start;
  gap: 12px 16px;
  min-width: 0;
}

/* ============ 风险告警与独立确认项 ============ */
.persona-risk-alert {
  align-items: flex-start;
  margin-bottom: 8px;
  border-radius: 10px !important;
}
.persona-risk-alert :deep(.v-alert__content) {
  min-width: 0;
  padding-top: 1px;
  font-size: 0.8125rem;
  line-height: 1.55;
}
.persona-risk-alert__title {
  margin-bottom: 3px;
  font-size: 0.875rem;
  font-weight: 600;
  line-height: 1.5;
}
.persona-risk-alert__list {
  margin: 0;
  padding-left: 1.15em;
  font-size: 0.8125rem;
  line-height: 1.6;
}
.persona-risk-alert__list li + li {
  margin-top: 2px;
}
.persona-nowrap {
  white-space: nowrap;
}
.persona-form-checkbox.v-input {
  flex: 0 0 auto;
}
.persona-confirm-checkbox {
  align-self: flex-start;
}
.persona-form-checkbox :deep(.v-selection-control--dirty .v-selection-control__input > .v-icon) {
  color: rgb(var(--v-theme-primary));
}

/* ============ 来源范围显式模式（全部 / 仅指定） ============ */
.persona-scope-field {
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}
.persona-scope-field__legend {
  display: block;
  float: none;
  width: 100%;
  margin: 0 0 2px;
  padding: 0;
  color: rgba(var(--v-theme-on-surface), 0.82);
  font-size: 0.8125rem;
  font-weight: 600;
  line-height: 1.5;
  letter-spacing: 0.01em;
}
.persona-scope-field__mode.v-input {
  flex: 0 0 auto;
  /* 给下方 outlined combobox 的浮起标签留出空间，避免紧贴范围单选行 */
  margin: 0 0 10px;
  padding: 0;
}
.persona-scope-field__mode :deep(.v-input__control) {
  min-height: 0;
}
.persona-scope-field__mode :deep(.v-selection-control-group) {
  flex-wrap: wrap;
  gap: 0 18px;
  margin: 0;
  padding: 0;
}
.persona-scope-field__mode :deep(.v-selection-control) {
  flex: 0 0 auto;
  min-height: 32px;
}
.persona-scope-field__mode :deep(.v-label) {
  padding-inline-start: 6px;
  color: rgba(var(--v-theme-on-surface), 0.86);
  font-size: 0.8125rem;
  opacity: 1;
}
/* R3：旧私聊来源 keep 时群范围锁定态（不显示会误导的「全部群聊」选中） */
.persona-scope-locked {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 12px;
  background: rgba(var(--v-theme-primary), 0.065);
  border: 1px solid rgba(var(--v-theme-primary), 0.2);
  border-radius: 8px;
}
.persona-scope-locked__icon {
  flex: 0 0 auto;
  margin-top: 2px;
  color: rgb(var(--v-theme-primary)) !important;
  opacity: 1 !important;
}
.persona-scope-locked__body {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}
.persona-scope-locked__title {
  color: rgba(var(--v-theme-on-surface), 0.92);
  font-size: 0.8125rem;
  font-weight: 600;
  line-height: 1.55;
  letter-spacing: 0.01em;
}
.persona-scope-locked__detail {
  display: inline-block;
}
.persona-scope-locked__groups {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 2px;
}
.persona-scope-locked__hint {
  color: rgba(var(--v-theme-on-surface), 0.66);
  font-size: 0.75rem;
  line-height: 1.6;
  text-wrap: pretty;
}
.persona-scope-all-note {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  padding: 9px 12px;
  color: rgba(var(--v-theme-on-surface), 0.82);
  background: rgba(var(--v-theme-primary), 0.06);
  border: 1px solid rgba(var(--v-theme-primary), 0.18);
  border-radius: 8px;
  font-size: 0.8125rem;
  line-height: 1.5;
}
.persona-scope-all-note :deep(.v-icon) {
  flex: 0 0 auto;
  margin-top: 2px;
}
.persona-scope-all-note strong {
  color: rgba(var(--v-theme-on-surface), 0.95);
  font-weight: 600;
}

/* ============ 来源 chip / 下拉选项：可读名称 + 次要原始 ID ============ */
.persona-scope-chip {
  max-width: 100%;
  height: auto;
  min-height: 28px;
  padding: 2px 4px 2px 10px !important;
  border-radius: 8px !important;
  background: rgba(var(--v-theme-on-surface), 0.07) !important;
  color: rgba(var(--v-theme-on-surface), 0.92) !important;
  font-size: 0.8125rem !important;
}
.persona-scope-chip :deep(.v-chip__content) {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  max-width: 100%;
  overflow: visible !important;
  white-space: normal !important;
  line-height: 1.3;
}
.persona-scope-chip__name {
  flex: 0 1 auto;
  min-width: 0;
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 500;
  letter-spacing: 0.01em;
}
.persona-scope-chip__id {
  flex: 0 1 auto;
  min-width: 0;
  max-width: 190px;
  padding: 1px 5px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: rgb(var(--v-theme-onSurfaceVariant, 198, 197, 208));
  background: rgba(var(--v-theme-on-surface), 0.06);
  border-radius: 4px;
  font-size: 0.6875rem;
  line-height: 1.45;
  letter-spacing: 0;
  cursor: default;
}
.persona-scope-chip__remove {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  margin: 0;
  padding: 0;
  color: rgb(var(--v-theme-onSurfaceVariant, 198, 197, 208));
  background: transparent;
  border: 0;
  border-radius: 50%;
  cursor: pointer;
  transition: color var(--iris-transition), background-color var(--iris-transition);
}
.persona-scope-chip__remove :deep(.v-icon) {
  width: 18px;
  height: 18px;
  color: inherit !important;
  /* v-chip 默认会把内部图标缩到 13px，这里固定为设计要求的 18px mdi-close */
  font-size: 18px !important;
  opacity: 1 !important;
}
.persona-scope-chip__remove:hover {
  color: rgb(var(--v-theme-onSurface, 228, 227, 235));
  background: rgba(var(--v-theme-on-surface), 0.1);
}
.persona-scope-chip__remove:focus-visible {
  color: rgb(var(--v-theme-onSurface, 228, 227, 235));
  outline: 2px solid rgb(var(--v-theme-primary));
  outline-offset: 1px;
}
.persona-scope-option {
  min-height: 56px !important;
  padding-top: 6px !important;
  padding-bottom: 6px !important;
}
.persona-scope-option :deep(.v-list-item__content) {
  min-width: 0;
  padding-top: 0;
  padding-bottom: 0;
}
.persona-scope-option :deep(.v-list-item-subtitle) {
  opacity: 1 !important;
}
.persona-scope-option__name {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: rgba(var(--v-theme-on-surface), 0.92);
  font-size: 0.875rem;
  font-weight: 500;
  line-height: 1.45;
}
.persona-scope-option__id {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: rgb(var(--v-theme-onSurfaceVariant, 198, 197, 208));
  font-size: 0.72rem;
  line-height: 1.5;
  letter-spacing: 0;
}

/* ============ 私聊语料确认 + 隐私说明 ============ */
.persona-private-block {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}
.persona-private-checkbox {
  align-self: flex-start;
}
.persona-privacy-note {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin-left: 2px;
  color: rgba(var(--v-theme-on-surface), 0.66);
  font-size: 13px;
  font-weight: 400;
  line-height: 1.55;
  letter-spacing: 0.01em;
}
.persona-privacy-note__icon {
  flex: 0 0 auto;
  margin-top: 1px;
  color: rgb(var(--v-theme-onSurfaceVariant, 198, 197, 208)) !important;
  opacity: 0.9;
}
.persona-privacy-note__content {
  min-width: 0;
  text-wrap: pretty;
}
.persona-privacy-status {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 20px;
  margin-right: 6px;
  padding: 0 7px;
  color: rgb(var(--v-theme-onSurfaceVariant, 198, 197, 208));
  background: rgba(var(--v-theme-on-surface), 0.06);
  border: 1px solid var(--iris-border-color-strong);
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  line-height: 18px;
  letter-spacing: 0.01em;
  white-space: nowrap;
  vertical-align: top;
}
.persona-privacy-status :deep(.v-icon) {
  color: inherit !important;
  opacity: 1 !important;
}
.persona-privacy-status--on {
  color: rgb(var(--v-theme-success));
  background: rgba(var(--v-theme-success), 0.12);
  border-color: rgba(var(--v-theme-success), 0.26);
}
.persona-privacy-status--off {
  color: rgb(var(--v-theme-warning));
  background: rgba(var(--v-theme-warning), 0.12);
  border-color: rgba(var(--v-theme-warning), 0.28);
}
.persona-privacy-status--unknown {
  color: rgb(var(--v-theme-onSurfaceVariant, 198, 197, 208));
  background: rgba(var(--v-theme-on-surface), 0.06);
  border-color: var(--iris-border-color-strong);
}

/* ============ 旧任务私聊来源迁移：独立展示 + 显式三选一 ============ */
.persona-migration-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
  padding: 14px 16px;
  background: rgba(var(--v-theme-info), 0.085);
  border: 1px solid rgba(var(--v-theme-info), 0.22);
  border-radius: 10px;
}
.persona-migration-panel__header {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  min-width: 0;
}
.persona-migration-panel__icon {
  flex: 0 0 auto;
  margin-top: 1px;
  color: rgb(var(--v-theme-info)) !important;
  opacity: 1 !important;
}
.persona-migration-panel__intro {
  min-width: 0;
}
.persona-migration-panel__title {
  font-size: 0.8125rem;
  font-weight: 600;
  line-height: 1.5;
  color: rgba(var(--v-theme-on-surface), 0.94);
}
.persona-migration-panel__desc {
  margin: 2px 0 0;
  color: rgba(var(--v-theme-on-surface), 0.72);
  font-size: 0.75rem;
  line-height: 1.6;
}
.persona-migration-panel__desc code {
  padding: 0 3px;
  color: rgb(var(--v-theme-info));
  background: rgba(var(--v-theme-info), 0.12);
  border-radius: 3px;
  font-size: 0.71875rem;
}
.persona-migration-keys {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-left: 28px;
  padding: 8px 10px;
  background: rgba(var(--v-theme-on-surface), 0.04);
  border-radius: 8px;
}
.persona-migration-keys__label {
  color: rgba(var(--v-theme-on-surface), 0.64);
  font-size: 0.72rem;
  font-weight: 600;
  line-height: 1.5;
  letter-spacing: 0.02em;
}
.persona-migration-keys__list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.persona-migration-keys__list code {
  display: inline-block;
  max-width: 100%;
  padding: 2px 6px;
  color: rgba(var(--v-theme-on-surface), 0.88);
  background: rgba(var(--v-theme-on-surface), 0.06);
  border-radius: 4px;
  font-family: 'JetBrains Mono', 'Fira Code', Consolas, Monaco, monospace;
  font-size: 0.71875rem;
  line-height: 1.5;
  white-space: normal;
  overflow-wrap: anywhere;
  word-break: break-all;
}
.persona-migration-options {
  flex: 0 0 auto;
  margin: 0;
  padding: 0;
}
.persona-migration-options :deep(.v-input__control) {
  min-height: 0;
}
.persona-migration-options :deep(.v-selection-control-group) {
  gap: 2px;
}
.persona-migration-option {
  flex: 0 0 auto;
  min-height: 0 !important;
}
.persona-migration-option :deep(.v-selection-control) {
  align-items: flex-start;
  min-height: 0;
}
.persona-migration-option :deep(.v-selection-control__wrapper) {
  height: 22px;
}
.persona-migration-option :deep(.v-label) {
  min-width: 0;
  padding-inline-start: 8px;
  opacity: 1;
}
.persona-migration-option__body {
  display: flex;
  flex-direction: column;
  gap: 1px;
  padding: 1px 0 5px;
  min-width: 0;
}
.persona-migration-option__title {
  color: rgba(var(--v-theme-on-surface), 0.88);
  font-size: 0.8125rem;
  font-weight: 600;
  line-height: 1.5;
  letter-spacing: 0.01em;
}
.persona-migration-option__desc {
  color: rgba(var(--v-theme-on-surface), 0.68);
  font-size: 0.75rem;
  font-weight: 400;
  line-height: 1.55;
  text-wrap: pretty;
}
.persona-migration-option :deep(.v-selection-control--dirty) .persona-migration-option__title {
  color: rgba(var(--v-theme-on-surface), 0.98);
}
.persona-migration-effect {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  padding-top: 9px;
  color: rgba(var(--v-theme-on-surface), 0.84);
  border-top: 1px solid rgba(var(--v-theme-info), 0.22);
  font-size: 0.75rem;
  line-height: 1.6;
}
.persona-migration-effect__icon {
  flex: 0 0 auto;
  margin-top: 2px;
  color: rgb(var(--v-theme-info)) !important;
  opacity: 1 !important;
}
.persona-migration-effect strong {
  color: rgba(var(--v-theme-on-surface), 0.95);
  font-weight: 600;
}

/* ============ 高级设置：默认折叠的 Provider 面板 ============ */
.persona-advanced-panels {
  background: transparent !important;
  border-radius: 10px;
}
.persona-advanced-panels :deep(.v-expansion-panel) {
  color: rgba(var(--v-theme-on-surface), 0.9);
  background: rgba(var(--v-theme-on-surface), 0.03) !important;
  border: 1px solid var(--iris-border-color);
  border-radius: 10px !important;
  box-shadow: none !important;
}
.persona-advanced-panels :deep(.v-expansion-panel--active) {
  border-color: rgba(var(--v-theme-primary), 0.24);
}
.persona-advanced-panels :deep(.v-expansion-panel-title) {
  min-height: 52px;
  padding: 10px 16px;
  color: rgba(var(--v-theme-on-surface), 0.92);
  font-size: 0.875rem;
}
.persona-advanced-panels :deep(.v-expansion-panel-title__overlay) {
  border-radius: 10px;
}
.persona-advanced-panel__title-content {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  align-items: flex-start;
  gap: 3px;
  min-width: 0;
}
.persona-advanced-panel__heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  min-width: 0;
}
.persona-advanced-panel__icon {
  flex: 0 0 auto;
  margin-right: 8px;
}
.persona-advanced-panel__label {
  font-weight: 500;
  letter-spacing: 0.01em;
}
.persona-advanced-panel__status {
  margin-left: 8px;
  font-weight: 500;
  letter-spacing: 0.01em;
}
/* W5：实际默认 Provider 的生成 / 审查两阶段摘要，窄屏可换行 */
.persona-advanced-panel__summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 1px 6px;
  min-width: 0;
  max-width: 100%;
  color: rgb(var(--v-theme-onSurfaceVariant, 198, 197, 208));
  font-size: 0.75rem;
  font-weight: 400;
  line-height: 1.5;
  letter-spacing: 0.005em;
}
.persona-advanced-panel__summary-part {
  min-width: 0;
  overflow-wrap: anywhere;
}
.persona-advanced-panel__summary-sep {
  flex: 0 0 auto;
  opacity: 0.55;
}
.persona-advanced-panels :deep(.v-expansion-panel-text__wrapper) {
  padding: 0 16px 16px;
}
.persona-advanced-panel__hint {
  margin: 0 0 12px;
  color: rgba(var(--v-theme-on-surface), 0.7);
  font-size: 0.75rem;
  line-height: 1.6;
  overflow-wrap: anywhere;
}
@media (max-width: 640px) {
  .persona-field-grid {
    grid-template-columns: minmax(0, 1fr);
  }
  .persona-dialog-submit-error {
    gap: 8px;
    padding: 10px 16px;
  }
  .persona-dialog-submit-error__retry.v-btn {
    padding-inline: 8px !important;
  }
}
@media (max-width: 1080px) {
  .persona-hero__layout {
    align-items: stretch;
    flex-direction: column;
  }
  .persona-hero__actions {
    flex-wrap: wrap;
  }
}
@media (max-width: 700px) {
  .persona-evolution-view :deep(.v-card-title) { flex-wrap: wrap; gap: 6px; }
  .persona-hero__actions > :deep(.v-btn:not(.v-btn--icon)) {
    flex: 1 1 210px;
  }
  .persona-onboarding-cta {
    border-top: 1px solid rgba(var(--v-theme-primary), 0.1);
    border-left: 0;
  }
}
</style>
