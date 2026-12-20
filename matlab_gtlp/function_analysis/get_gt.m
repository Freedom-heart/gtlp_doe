function [dep_list] = get_gt(x,z,N,direction,marker_pos,width_of_AOI)
% 输入：
% x: 横轴
% z：测量形貌高度
% N：有效的GT块数
% direction: GT顺序，1:递增，0：递减
% marker_pos：用于定位的首尾GT块个数 
% [0 0]：无定位块；[0 1]：无首块；[1 1]：首尾均有
% width_of_AOI：用于取平均的宽度
% 输出：
% dep_list：深度序列
x = x(:)';
z = z(:)';
if nargin<6
    width_of_AOI = 5; % in um
end
if nargin<5
    marker_pos = [1,1];
end
if nargin<4
    direction = 1;
end
if_lev = false;
index = find(~isnan(z),1,'first'):find(~isnan(z),1,'last');
z = z(index);
dx = mean(diff(x));
x = (1:length(z))*dx;
% input pos
dep = zeros(1,N);
lev = zeros(1,N);
x_put = zeros(1,2);
figure
if marker_pos(2)~=1
    show_ratio = 0.35;
    show_ind = round(length(z)*show_ratio);
    plot(x(1:show_ind),z(1:show_ind))
    title('输入第1/10个位置')
    drawnow
    [x_put(1),~] = ginput(1);
    title('输入第10/10个位置')
    drawnow
    [x_put(2),~] = ginput(1);
    period = diff(x_put)/(9);
else
    show_ratio = 0.2;
    show_ind = round(length(z)*show_ratio);
    plot(x(1:show_ind),z(1:show_ind))
    title('输入最前的位置')
    [x_put(1),~] = ginput(1);
    show_ind = round(length(z)*(1-show_ratio)):length(z);
%     show_ind = round(length(z)*(1-show_ratio-0.4)):round(length(z)*(1-show_ratio-0.2));
    plot(x(show_ind),z(show_ind))
    title('输入最后的位置')
    [x_put(2),~] = ginput(1);
    close(gcf)
    period = diff(x_put)/(N-1+sum(marker_pos));
end
%input zero point
figure('Position',[0,100,1000,400])
show_ind = round(length(z)*show_ratio);
plot(1:show_ind,z(1:show_ind))
title('输入最前的参考零位置')
[zero_pos1,~] = ginput(1);
close(gcf)
figure('Position',[0,100,1000,400])
show_ind = round(length(z)*(1-show_ratio)):length(z);
plot(show_ind,z(show_ind))
title('输入最后的参考零位置')
[zero_pos2,~] = ginput(1);
close(gcf)

% detrend
trend = (1:length(z))/(zero_pos1-zero_pos2) * (z(round(zero_pos1))-z(round(zero_pos2))) + z(round(zero_pos2));
z = z - trend;
z = z-z(round(zero_pos1));
% clip & extract
figure
plot(x,z)
title('图上点击左键关闭')
hold on
for jj=1:N
    x_tmp = x_put(1) + period*(jj-(1-marker_pos(1)));
    x_tmp2 = x_put(1) + period*(jj-0.5-(1-marker_pos(1)));
    line(x_tmp*[1 1],ylim,'linewidth',1.5,'color','r')
    line(x_tmp2*[1 1],ylim,'linewidth',1.5,'color','g')
    dim = [x_tmp-width_of_AOI/2,min(ylim),width_of_AOI,diff(ylim)];
    dim_fig = dsxy2figxy(gca,dim);
    annotation('rectangle',dim_fig,...
        'FaceColor','red','FaceAlpha',.2)
    x_ind1 = find(x>=x_tmp-width_of_AOI/2,1,"first");
    x_ind2 = find(x<=x_tmp+width_of_AOI/2,1,"last");
    dep(jj) = mean(z(x_ind1:x_ind2));
    lev(jj) = mean(z(find(x>x_tmp2,1,"first")));
end
if if_lev
    dep_list = lev-dep;
else
    dep_list = -dep;
end
if direction==1
    dep_list = flip(dep_list);
end
ginput(1);
close
figure
plot(dep_list,'.-')
title('gt曲线 图上点击左键关闭')
xlabel('Index')
ginput(1);
close
end