#!/bin/bash

set -u


BASE="$1"

HANDLER="$HOME/.local/lib/yt-viz/ytfzf-player"

SELECTED="$BASE/selected"


wait_for_c() {

    local key


    while true; do

        IFS= read \
            -r \
            -s \
            -n 1 \
            key


        if [[ "${key,,}" == "c" ]]; then

            return 0

        fi

    done

}


while true; do

    rm -f \
        "$SELECTED"


    clear


    printf '\n'
    printf '\033[1;35m󰎆 YT•VIZ SEARCH\033[0m\n'
    printf '\033[2mEnter = play  •  Esc = cancel\033[0m\n'
    printf '\n'


    env \
        FZF_DEFAULT_OPTS='--layout=reverse --height=100% --border=none --pointer=> --marker=* --color=bg+:#2a2233,bg:#15101d,spinner:#6b3d85,hl:#c9b8d8,fg:#806b91,header:#6b3d85,info:#9268a8,pointer:#c9b8d8,marker:#c9b8d8,fg+:#c9b8d8,prompt:#6b3d85,hl+:#6b3d85' \
        YTFZF_ENABLE_FZF_DEFAULT_OPTS=1 \
        ytfzf \
        --force-youtube \
        -u "$HANDLER"


    if [[ -f "$SELECTED" ]]; then

        clear


        printf '\n'
        printf '\033[1;35m󰎆 SEARCH PAUSED\033[0m\n'
        printf '\n'

        printf 'A track is playing.\n'
        printf '\n'

        printf '\033[1;37mPress C to search again.\033[0m\n'


        wait_for_c

        continue

    fi


    clear


    printf '\n'
    printf '\033[2mSearch closed.\033[0m\n'
    printf '\n'

    printf '\033[1;37mPress C to search again.\033[0m\n'


    wait_for_c

done
