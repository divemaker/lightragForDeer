#! /bin/bash
downloader=
download_dir=
conf_file_path=/opt/apps/cn.huorong.esm/files/etc
int_cache_dir='/tmp/.huorong_inst'
os=
host=$HRADDR
inst_pwd=

init_downloader() {
	curl=`curl --version 2> /dev/null`
	wget=`wget --version 2> /dev/null`
	if [ "${curl#*"curl"}" != "$curl" ]; then
		downloader="curl"
	elif [ "${wget#*"Wget"}" != "$wget" ]; then
		downloader="wget"
	else
		echo "Please instll curl or wget"
		exit 1
	fi
}

init_download_dir() {
	mktemp=`mktemp --version 2> /dev/null`
	if [ "${mktemp#*"mktemp"}" != "$mktemp" ]; then
		download_dir=`mktemp  -d /tmp/.huorong_inst.XXXXXX`
	else
		while :
		do
			suffix=`date +%s`
			download_dir=/tmp/.huorong_inst.$suffix
			if [ -d $download_dir ]; then
				sleep 1
				continue
			fi
			mkdir -p $download_dir
			break
		done
	fi
}

handle_data() {
	line=$1
	if [ "${line#*\"}" != "$line" ]; then
		line=${line#*\"}
		line=${line%*\"}
	elif [ "${line#*\'}" != "$line" ]; then
		line=${line#*\'}
		line=${line%*\'}
	else
		line=${line#*'='}
	fi  
	line=`echo $line | tr 'A-Z' 'a-z'`
	if [ "${line#*' '}" != "${line}" ]; then
		t=${line#*' '}
		line=${line%*' '${t}}
	fi
}

read_os_release_id() {
	[ -r $1 ] && file=$1
	[ "$file" = "" ] && [ -r $2 ] && file=$2
	[ ! -n "$file" ] && return 1
	while read -r line
	do
		[ "${line#*"ID="}" = "$line" ] && continue
		[ "${line#*"_ID"}" != "$line" ] && continue
		handle_data $line
		os="00_linux_client_v2_${framework}_desktop_${line}"
		break
	done < $1
	return 0
}

read_os_release_version() {
	[ -r $1 ] && file=$1
	[ "$file" = "" ] && [ -r $2 ] && file=$2
	[ ! -n "$file" ] && return 1
	while read -r line
	do
		[ "${line#*"VERSION="}" = "$line" ] && continue  
		handle_data $line
		[ "$os" = "" ] && break
		os=${os}_${line}
		break
	done < $file
	return 0
}

init_framework() {
	if [ `uname -m` = "x86_64" ]; then
		framework="amd64"
	elif [ `uname -m` = "aarch64" ]; then
		framework="aarch64"
	elif [ `uname -m` = "mips64" ]; then
		framework="mips64le"
	elif [ `uname -m` = "loongarch64" ]; then
		framework="loongarch64"
	else
		echo "Unsupported CPU architecture: $(uname -m)."
		exit 1
	fi
}

init_os_product() {
	systemfile_etc="/etc/os-release"
	systemfile_usr="/usr/lib/os-release"
	framework=
	init_framework
	read_os_release_id $systemfile_etc $systemfile_usr
	read_os_release_version $systemfile_etc $systemfile_usr
	[ "$os" = "" ] && os="00_linux_client_v2_${framework}_desktop_linux"
}

parse_host() {
	if [ ! -n "$instfn" ]; then
		return
	fi

	host=${instfn#*(}
	if [ "$host" = "$instfn" ]; then
		host=
		return
	fi
	bracket=')'
	while :
	do
		if [ "${host#*$bracket}" != "$host" ]; then
			host=${host%)*}
		else
			break
		fi
	done
	if [ "${host#*"http_"}" != "$host" ]; then
		t="http://"
		host=${host#*"http_"}
		host=${t}"${host}"
	fi
	if [ "${host#*"https_"}" != "$host" ]; then
		t="https://"
		host=${host#*"https_"}
		host=${t}"${host}"
	fi
	while :
	do
		if [ "${host%_*}" != "$host" ]; then
			t=":"${host##*_}
			host=${host%_*}
			host=${host}"$t"
		else
			break
		fi
	done
}

post_request() {
	if [ "${host%/*}" != "http:/" ] && [ "${host%/*}" != "https:/" ]; then
			host=${host%?}
	fi

	if [ "${host%_*}" != "$host" ]; then
		t=":"${host##*_}
		host=${host%_*}
		host=${host}"$t"
	fi

	if [ "$downloader" = "curl" ]; then
		http_code=`curl -s -k --tlsv1.2 -o /dev/null -w "%{http_code}" $host/upgrade/preinstall`
	else
		content=`wget -Sq --output-document=- $host/upgrade/preinstall --no-check-certificate 2>&1`
		if [ ! -n "$content" ]; then
			echo -e "\033[31mError \033[0m" wget response is null
		else
			[ -z "${content##*403*}" ] && http_code=403
			[ -z "${content##*401*}" ] && http_code=401
			[ -z "${content##*200*}" ] && http_code=200
		fi
	fi
}

check_inst_passwd() {
	while :
	do
		if [ ! -n "$passwd" ]; then
			stty -echo
			read -p "Please input password:" passwd
			stty echo
		fi

		if [ ! -n "$passwd" ]; then
		    continue
		fi

		if [ "$downloader" = "curl" ]; then
			http_code=`curl -s -k --tlsv1.2 -o /dev/null -w "%{http_code}" $host/upgrade/preinstall?pwd=$passwd`
		else
			content=`wget -Sq --output-document=- $host/upgrade/preinstall?pwd=$passwd --no-check-certificate 2>&1`
		    if [ ! -n "$content" ]; then
				echo -e "\033[31mError \033[0m" wget response is null.
				break
			else
				[ -z "${content##*403*}" ] && http_code=403
				[ -z "${content##*401*}" ] && http_code=401
				[ -z "${content##*200*}" ] && http_code=200
			fi
		fi
		if [ $http_code -eq 200 ]; then
			echo -e ""
			inst_pwd=$passwd
			break
		else
			echo -e "\nPassword error."
			passwd=
		fi
	done
}

check_update_link() {
	post_request
	
	if [ $http_code -eq 403 ]; then
		echo -e "\033[31mError \033[0m" Install failed!
		exit 1
	elif [ $http_code -eq 401 ]; then
		check_inst_passwd
	elif [ ! $http_code -eq 200 ]; then
		echo -e "\033[31mError \033[0m" response code: $http_code
	fi
}

handle_download_addr() {
	if [ "$downloader" = "curl" ]; then
		jRespone=`curl -s -k --tlsv1.2 "$host/upgrade/upgrade2?product=$os&sha2=true" -H "Accept: application/json"`
	else
		jRespone=`wget -q --output-document=- "$host/upgrade/upgrade2?product=$os&sha2=true" --no-check-certificate`
	fi

	jResult=
	jData=${jRespone##*'{'}
	while :
	do
		jResult=${jData%%','*}
		if [ "${jResult#*"relative"}" != "$jResult" ]; then
			jResult=${jResult#*':'}
			jResult=${jResult#*'"'}
			jResult=${jResult%'"'*}
			break
		fi
		jData=${jData#*','}
	done

	curl -k --tlsv1.2 -s -L $host/${jResult}inst/update.deb -o $download_dir/update.deb >/dev/null 2>&1
	if [ ! -f "$download_dir/update.deb" ]; then
		wget -P $download_dir $host/${jResult}inst/update.deb >/dev/null --no-check-certificate 2>&1
		if [ ! -f "$download_dir/update.deb" ]; then
			echo -e "\033[31mError: Not download install file.\033[0m"
			exit 1
		fi
	fi
}

post_to_center() {
	if [ ! -n "$host" ]; then
		instfn="${0##*/}"
		parse_host
	fi

	while :
	do
		if [ ! -n "$host" ]; then
			read -p "please input huorong center domain[:port]" host
		fi

		if [ ! -n "$host" ]; then
			continue
		fi

		if [ "${host#*"https://"}" = "$host" ]; then
			if [ "${host#*"http://"}" = "$host" ]; then
				t="https://"
				host=${t}$host
			fi
		fi

		http_code=0
		check_update_link
		if [ $http_code -eq 200 ]; then
			break
		else
			host=
		fi
	done
}

install() {
	if [ "${os#*"uos"}" != "$os" ]; then
		[ -d $int_cache_dir ] && rm -rf $int_cache_dir
		mkdir -p $int_cache_dir
		if [ $inst_pwd ]; then
			echo $inst_pwd > $int_cache_dir/inst_pwd
		fi
		echo $host > $int_cache_dir/update_link.txt
		mv $download_dir/update.deb $int_cache_dir/update.deb
		deepin-deb-installer $int_cache_dir/update.deb
		rm -rf $int_cache_dir
	else
		sudo UPDATE_LINK=$host UPDATE_FILE=$download_dir/update.deb HR_INSTPWD=$inst_pwd dpkg -i $download_dir/update.deb
	fi
	rm -rf $download_dir
}

main() {
	init_downloader
	init_download_dir
	init_os_product
	post_to_center
	handle_download_addr
	install
}

main
