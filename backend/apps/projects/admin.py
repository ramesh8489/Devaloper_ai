from django.contrib import admin

from apps.projects.models import (
    Checkpoint,
    GitRepository,
    Project,
    ProjectConfiguration,
    ProjectFile,
)

admin.site.register(Project)
admin.site.register(ProjectConfiguration)
admin.site.register(ProjectFile)
admin.site.register(Checkpoint)
admin.site.register(GitRepository)

