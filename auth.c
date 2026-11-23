#include <stdio.h>
#include <string.h>

/* 網頁傳入的每筆指令有四行。 */
int readLine(char text[], int size) {
    if (fgets(text, size, stdin) == NULL) {
        return 0;
    }
    text[strcspn(text, "\r\n")] = '\0';
    return 1;
}

int validField(const char text[]) {
    return text[0] != '\0' && strlen(text) < 31 &&
           strpbrk(text, " \t") == NULL;
}

void reply(const char result[]) {
    puts(result);
    fflush(stdout);
}

int main(void) {
    char accounts[100][31];   // 最多 100 個帳號
    char passwords[100][31];  // 密碼和帳號用同一個位置
    int count = 0;            // 已註冊的人數
    char account[31];
    char password[31];
    char choice[10];
    int found;
    int i;
    char sessions[100][65] = {{0}};
    char action[128], inputAccount[128], inputPassword[128], token[128];

    while (1) {
        if (!readLine(action, sizeof(action)) ||
            !readLine(inputAccount, sizeof(inputAccount)) ||
            !readLine(inputPassword, sizeof(inputPassword)) ||
            !readLine(token, sizeof(token))) {
            break;
        }

        if (strcmp(action, "logout") == 0 || strcmp(action, "status") == 0) {
            const char *result = "signed-out";
            for (i = 0; token[0] != '\0' && i < count; i++) {
                if (strcmp(sessions[i], token) == 0) {
                    if (strcmp(action, "logout") == 0) {
                        sessions[i][0] = '\0';
                    } else {
                        result = "signed-in";
                    }
                    break;
                }
            }
            reply(result);
            continue;
        }

        /* 把網頁的操作轉成 main.c 原本的選項。 */
        if (strcmp(action, "register") == 0) {
            strcpy(choice, "1");
        } else if (strcmp(action, "login") == 0 && strlen(token) == 64) {
            strcpy(choice, "2");
        } else {
            reply("invalid");
            continue;
        }
        if (!validField(inputAccount)) {
            reply("invalid");
            continue;
        }
        strcpy(account, inputAccount);

        // -1 代表找不到帳號。
        found = -1;
        for (i = 0; i < count; i++) {
            if (strcmp(accounts[i], account) == 0) {
                found = i;
                break;
            }
        }

        if (strcmp(choice, "1") == 0) {
            if (found != -1) {
                reply("duplicate");
                continue;
            }

            if (count == 100) {
                reply("full");
                continue;
            }
        }

        if (!validField(inputPassword)) {
            reply("invalid");
            continue;
        }
        strcpy(password, inputPassword);

        if (strcmp(choice, "1") == 0) {
            strcpy(accounts[count], account);
            strcpy(passwords[count], password);
            count++;
            sessions[count - 1][0] = '\0';
            reply("registered");
        } else {
            if (found != -1 && strcmp(passwords[found], password) == 0) {
                strcpy(sessions[found], token);
                reply("signed-in");
                continue;
            }

            reply("wrong");
        }
    }

    return 0;
}
