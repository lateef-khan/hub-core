# Which package versions of one image the registry should drop. The input is GitHub's list of the
# package's versions (each has an `id` and `metadata.container.tags`). The output is
# {"delete": [version ids], "keep": [the managed tags that stay]}.
#
#   --argjson count   how many of the newest managed tags to keep (a tag sorts by its dotted numbers)
#   --arg managed     a regex: the tags this clean-up may delete (release tags, or `^base-`)
#   --argjson keep    more managed tags to keep: this release, or the bases a kept image starts from
#
# A version goes when it has a managed tag and none of its tags is kept. A version with only other
# tags (such as `latest`) stays, and so does one with no tag: it can be a part of a kept image.
def tags: .metadata.container.tags // [];

. as $versions
| ([$versions[] | tags[] | select(test($managed))] | unique
    | sort_by(split(".") | map(tonumber? // 0))
    | reverse
    | .[:$count]) as $newest
| (($newest + $keep) | unique) as $kept
| [$versions[]
    | select((tags | map(select(test($managed))) | length) > 0
        and (tags | map(select(. as $tag | $kept | index($tag))) | length) == 0)] as $gone
| {
    delete: [$gone[] | .id],
    keep: [$versions[] | select(. as $version | $gone | index($version) | not) | tags[] | select(test($managed))] | unique
  }
